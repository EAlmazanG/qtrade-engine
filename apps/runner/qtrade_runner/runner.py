import json
import logging
import os
import re
import signal
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, DecimalException, localcontext
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from sqlite3 import Connection, Row
from threading import Event
from typing import Protocol

from qtrade_adapters.kraken import PAIR_KEYS, PAPER_MAX_LOOKBACK
from qtrade_engine.backtest import Candle, CloseThreshold, ExecutionCosts
from qtrade_engine.moving_average import MovingAverage

from qtrade_runner.feed import HourlyFeed, Snapshot
from qtrade_runner.store import audit, connect, migrate
from qtrade_runner.venue import Order, Outcome, PaperVenue, Side

logger = logging.getLogger(__name__)
MAX_OBSERVATION_AGE = timedelta(seconds=90)
ORDER_OPEN_WINDOW = timedelta(seconds=90)


@dataclass(frozen=True)
class Configuration:
    instrument: str
    threshold: Decimal | None
    order_quantity: Decimal
    initial_cash: Decimal
    max_notional: Decimal
    max_loss: Decimal
    costs: ExecutionCosts
    moving_average: MovingAverage | None = None
    research_evidence: dict[str, str] | None = None

    @property
    def history_length(self) -> int:
        return self.moving_average.slow_period if self.moving_average else 2

    @property
    def id(self) -> str:
        settings = asdict(self)
        if self.moving_average is None:
            del settings["moving_average"]
        else:
            settings["strategy_version"] = self.moving_average.version
        if self.research_evidence is None:
            del settings["research_evidence"]
        elif self.moving_average is None:
            settings["strategy_version"] = CloseThreshold.version
        material = json.dumps(settings, default=str, separators=(",", ":"), sort_keys=True)
        return sha256(material.encode()).hexdigest()


class Venue(Protocol):
    def balance(self) -> tuple[Decimal, Decimal]: ...

    def lookup(self, order_id: str) -> Outcome | None: ...

    def submit(self, order: Order) -> Outcome: ...


def load_config(path: Path) -> Configuration:
    raw = json.loads(path.read_bytes(), parse_float=Decimal)
    if ("threshold" in raw) == ("moving_average" in raw):
        raise ValueError("Select exactly one paper strategy")
    moving = None
    if "moving_average" in raw:
        periods = raw["moving_average"]
        if (
            not isinstance(periods, dict)
            or periods.keys() != {"fast_period", "slow_period"}
            or any(type(period) is not int for period in periods.values())
        ):
            raise ValueError("Paper moving averages require integer fast and slow periods")
        moving = MovingAverage(periods["fast_period"], periods["slow_period"])
        if moving.slow_period > PAPER_MAX_LOOKBACK:
            raise ValueError("Paper moving average exceeds the supported feed lookback")
    evidence = raw.get("research_evidence")
    if evidence is not None and (
        not isinstance(evidence, dict)
        or evidence.keys() != {"candidate_id", "evaluation_id", "source_experiment_id"}
        or any(
            not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
            for value in evidence.values()
        )
    ):
        raise ValueError("Invalid paper research evidence identifiers")
    config = Configuration(
        raw["instrument"],
        None if moving else Decimal(raw["threshold"]),
        Decimal(raw["order_quantity"]),
        Decimal(raw["initial_cash"]),
        Decimal(raw["max_notional"]),
        Decimal(raw["max_loss"]),
        ExecutionCosts(**{key: Decimal(value) for key, value in raw["costs"].items()}),
        moving,
        evidence,
    )
    values = (
        config.order_quantity,
        config.initial_cash,
        config.max_notional,
        config.max_loss,
    )
    if config.instrument not in PAIR_KEYS or any(not x.is_finite() or x <= 0 for x in values):
        raise ValueError("Invalid paper instrument or risk limits")
    if config.threshold is not None:
        CloseThreshold(config.threshold)
    if config.max_loss >= config.initial_cash or config.max_notional > config.initial_cash:
        raise ValueError("Paper account limits must fit the initial cash")
    return config


class Runner:
    def __init__(self, path: Path, config: Configuration, venue: Venue) -> None:
        self.path, self.config, self.venue = path, config, venue
        migrate(path)
        with connect(path) as db, db:
            db.execute(
                """INSERT OR IGNORE INTO bot(id,mode,config_id,cash,quantity,status)
                   VALUES (1,'paused',?,?,'0','starting')""",
                (config.id, str(config.initial_cash)),
            )
            if self._state(db)["config_id"] != config.id:
                raise ValueError("The saved account has a different configuration")
            db.execute(
                "UPDATE bot SET status='starting',heartbeat=NULL,instrument=? WHERE id=1",
                (config.instrument,),
            )

    def cycle(self, now: datetime, snapshot: Snapshot | None) -> None:
        if now.utcoffset() is None:
            raise ValueError("The runner clock requires a timezone")
        now = now.astimezone(UTC)
        time = now.isoformat()
        with localcontext(Context(prec=34)), connect(self.path) as db:
            fresh = (
                snapshot is not None
                and timedelta() <= now - snapshot.observed_at <= MAX_OBSERVATION_AGE
                and snapshot.open_time <= now < snapshot.open_time + timedelta(hours=1)
            )
            reconciled = self._reconcile(db, time)
            healthy = (
                "ready"
                if fresh and reconciled
                else ("stale_feed" if reconciled else "reconciliation_required")
            )
            if fresh and snapshot is not None and reconciled and self._risk_exceeded(db, snapshot):
                healthy = "risk_limit"
            elif fresh and snapshot is not None and reconciled and self.config.moving_average:
                if self._strategy_history(snapshot) is None:
                    healthy = "warming_up"
            prior_status = self._state(db)["status"]
            with db:
                db.execute("UPDATE bot SET heartbeat=?,status=? WHERE id=1", (time, healthy))
                if fresh and snapshot is not None:
                    db.execute(
                        "UPDATE bot SET quote_at=? WHERE id=1", (snapshot.observed_at.isoformat(),)
                    )
                if prior_status != healthy:
                    audit(db, time, "runner_status", "bot", status=healthy)
            closing = self._commands(db, time, snapshot if fresh else None, healthy, reconciled)

            if snapshot is not None and fresh and reconciled and not closing:
                self._signal(db, time, now, snapshot, healthy)

    def _state(self, db: Connection) -> Row:
        state = db.execute("SELECT * FROM bot WHERE id=1").fetchone()
        if not isinstance(state, Row):
            raise RuntimeError("Missing operational account")
        return state

    def _reconcile(self, db: Connection, time: str) -> bool:
        try:
            for row in db.execute(
                "SELECT * FROM orders WHERE status IN ('intent','unknown','partial')"
            ).fetchall():
                outcome = self.venue.lookup(row["id"])
                if outcome is None:
                    if row["status"] == "partial":
                        return False
                    with db:
                        db.execute(
                            "UPDATE orders SET status='unsubmitted' WHERE id=?", (row["id"],)
                        )
                        audit(db, time, "order_unsubmitted", row["id"])
                else:
                    self._apply(db, row["id"], outcome, time)
            state = self._state(db)
            actual = self.venue.balance()
            if (
                actual != (Decimal(state["cash"]), Decimal(state["quantity"]))
                or db.execute("SELECT 1 FROM orders WHERE status='partial' LIMIT 1").fetchone()
                is not None
            ):
                return False
        except (OSError, TimeoutError):
            return False
        with db:
            db.execute("UPDATE bot SET last_reconciled=? WHERE id=1", (time,))
        return True

    def _risk_exceeded(self, db: Connection, snapshot: Snapshot) -> bool:
        state = self._state(db)
        notional = Decimal(state["quantity"]) * snapshot.latest
        equity = Decimal(state["cash"]) + notional
        return (
            notional > self.config.max_notional
            or self.config.initial_cash - equity >= self.config.max_loss
        )

    def _strategy_history(self, quote: Snapshot) -> tuple[Candle, ...] | None:
        length = self.config.history_length
        candles = quote.history[-length:]
        if (
            len(candles) != length
            or candles[-1] != quote.closed
            or any(candle.closed_at - candle.opened_at != timedelta(hours=1) for candle in candles)
            or any(left.closed_at != right.opened_at for left, right in pairwise(candles))
        ):
            return None
        return candles

    def _commands(
        self,
        db: Connection,
        time: str,
        quote: Snapshot | None,
        healthy: str,
        reconciled: bool,
    ) -> bool:
        queued = db.execute(
            "SELECT * FROM commands WHERE status='queued' ORDER BY created_at,rowid LIMIT 100"
        ).fetchall()
        closing = False
        for command in queued:
            result = "applied"
            action = command["action"]
            if action == "pause":
                with db:
                    db.execute("UPDATE bot SET mode='paused' WHERE id=1")
                    self._finish_command(db, command, time, result)
                continue
            if action == "resume":
                result = "applied" if healthy == "ready" else healthy
                with db:
                    if result == "applied":
                        db.execute("UPDATE bot SET mode='running' WHERE id=1")
                    self._finish_command(db, command, time, result)
                continue
            if action == "cancel_pending":
                result = "applied" if reconciled else "reconciliation_required"
                with db:
                    for row in (
                        db.execute("SELECT id FROM orders WHERE status='unsubmitted'").fetchall()
                        if reconciled
                        else ()
                    ):
                        db.execute("UPDATE orders SET status='cancelled' WHERE id=?", (row["id"],))
                        audit(db, time, "order_cancelled", row["id"], command_id=command["id"])
            elif action == "close_position":
                closing = True
                order_id = sha256(("operator:" + command["id"]).encode()).hexdigest()
                prior = db.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
                if prior is not None and prior["status"] == "filled":
                    result = "applied"
                elif not reconciled:
                    result = "reconciliation_required"
                elif quote is None:
                    result = "stale_feed"
                else:
                    quantity = Decimal(self._state(db)["quantity"])
                    if quantity:
                        result = self._place(
                            db,
                            order_id,
                            "sell",
                            quantity,
                            quote.latest,
                            time,
                            time,
                            "operator",
                            command_id=command["id"],
                        )
                        if result in ("unknown", "partial"):
                            return True
                        if result == "filled":
                            result = "applied"
            else:
                result = "unsupported_command"
            with db:
                self._finish_command(db, command, time, result)
        return closing

    def _finish_command(self, db: Connection, command: Row, time: str, result: str) -> None:
        state = "applied" if result == "applied" else "rejected"
        db.execute(
            "UPDATE commands SET status=?,outcome=? WHERE id=?", (state, result, command["id"])
        )
        audit(db, time, "command_" + state, command["id"], actor=command["actor"], outcome=result)

    def _signal(
        self,
        db: Connection,
        time: str,
        now: datetime,
        quote: Snapshot,
        healthy: str,
    ) -> None:
        state = self._state(db)
        closed_at = quote.closed.closed_at.isoformat()
        previous = state["last_close"]
        if previous is not None and previous >= closed_at:
            return
        delay_ms = int((now - quote.open_time).total_seconds() * 1000)
        gap = previous is not None and datetime.fromisoformat(previous) < quote.closed.opened_at
        quantity = Decimal(state["quantity"])
        moving = self.config.moving_average
        candles = self._strategy_history(quote) if moving is not None else (quote.closed,)
        target = None
        if moving is None:
            assert self.config.threshold is not None
            target = CloseThreshold(self.config.threshold).target_position(quote.closed)
        elif candles:
            strategy = moving.start()
            for candle in candles:
                target = strategy.target_position(candle)

        reason = "signal"
        if gap:
            reason = "feed_gap"
        elif target is None:
            reason = "insufficient_history"
        elif now - quote.open_time > ORDER_OPEN_WINDOW:
            reason = "missed_open"
        elif state["mode"] != "running":
            reason = "paused"
        elif healthy != "ready":
            reason = str(healthy)
        elif target == int(quantity > 0):
            reason = "position_unchanged"

        observation = None
        if self.config.research_evidence:
            observation = {
                "open_at": quote.open_time.isoformat(),
                "opening": str(quote.opening),
                "closed_at": closed_at,
                "observed_at": quote.observed_at.isoformat(),
                "observed_delay_ms": int(
                    (quote.observed_at - quote.open_time).total_seconds() * 1000
                ),
                "decision_delay_ms": delay_ms,
                "closing_prices": [str(candle.closing) for candle in candles or ()],
                "position": str(quantity),
                "target": target,
                "decision": reason,
            }

        if reason != "signal":
            with db:
                db.execute(
                    "UPDATE bot SET last_close=?,next_open_delay_ms=? WHERE id=1",
                    (closed_at, delay_ms),
                )
                if observation is not None:
                    audit(db, time, "paper_observation", self.config.id, **observation)
                if gap:
                    audit(
                        db, time, "feed_gap", "bot", previous_close=previous, next_close=closed_at
                    )
                elif now - quote.open_time > ORDER_OPEN_WINDOW:
                    audit(db, time, "missed_open", "bot", close_at=closed_at)
            return

        side: Side = "buy" if target else "sell"
        order_quantity = self.config.order_quantity if target else quantity
        order_id = sha256((self.config.id + closed_at + side).encode()).hexdigest()
        self._place(
            db,
            order_id,
            side,
            order_quantity,
            quote.opening,
            quote.open_time.isoformat(),
            time,
            "signal",
            close_at=closed_at,
            delay_ms=delay_ms,
            observation=observation,
        )

    def _place(
        self,
        db: Connection,
        order_id: str,
        side: Side,
        quantity: Decimal,
        quote: Decimal,
        event_at: str,
        time: str,
        origin: str,
        *,
        close_at: str | None = None,
        delay_ms: int | None = None,
        command_id: str | None = None,
        observation: dict[str, object] | None = None,
    ) -> str:
        price = self.config.costs.execution_price(quote, side)
        amount = quantity * price
        fee = self.config.costs.commission(amount)
        with db:
            if observation is not None:
                audit(
                    db, time, "paper_observation", self.config.id, **observation, order_id=order_id
                )
            if close_at is not None:
                strategy = self.config.moving_average or CloseThreshold
                db.execute(
                    "UPDATE bot SET last_close=?,next_open_delay_ms=? WHERE id=1",
                    (close_at, delay_ms),
                )
                audit(
                    db,
                    time,
                    "signal",
                    order_id,
                    side=side,
                    close_at=close_at,
                    config_id=self.config.id,
                    strategy=strategy.identifier,
                    strategy_version=strategy.version,
                    cost_model_version=ExecutionCosts.version,
                    **(
                        {"research_evidence": self.config.research_evidence}
                        if self.config.research_evidence
                        else {}
                    ),
                )
            if side == "buy" and amount > self.config.max_notional:
                audit(db, time, "order_blocked", order_id, reason="notional_limit")
                return "notional_limit"
            previous = db.execute("SELECT status FROM orders WHERE id=?", (order_id,)).fetchone()
            if previous:
                return str(previous["status"])
            db.execute(
                "INSERT INTO orders VALUES (?,?,?,?,?,?,'intent')",
                (order_id, side, str(quantity), str(price), str(fee), event_at),
            )
            audit(
                db,
                time,
                "order_intent",
                order_id,
                origin=origin,
                side=side,
                instrument=self.config.instrument,
                command_id=command_id,
            )
        try:
            outcome = self.venue.submit(Order(order_id, side, quantity, price, fee, event_at))
        except (TimeoutError, OSError):
            with db:
                db.execute("UPDATE orders SET status='unknown' WHERE id=?", (order_id,))
                db.execute("UPDATE bot SET status='reconciliation_required' WHERE id=1")
                audit(db, time, "order_unknown", order_id)
            return "unknown"
        self._apply(db, order_id, outcome, time)
        return outcome.status

    def _apply(self, db: Connection, order_id: str, outcome: Outcome, time: str) -> None:
        with db:
            row = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            state = self._state(db)
            if row["status"] == outcome.status and (
                Decimal(state["cash"]),
                Decimal(state["quantity"]),
            ) == (outcome.cash, outcome.quantity):
                return
            db.execute("UPDATE orders SET status=? WHERE id=?", (outcome.status, order_id))
            db.execute(
                "UPDATE bot SET cash=?,quantity=? WHERE id=1",
                (str(outcome.cash), str(outcome.quantity)),
            )
            if outcome.status == "partial":
                db.execute("UPDATE bot SET status='reconciliation_required' WHERE id=1")
            audit(
                db,
                time,
                "order_" + outcome.status,
                order_id,
                cash=str(outcome.cash),
                position=str(outcome.quantity),
                side=row["side"],
                price=row["price"],
                quantity=row["quantity"],
                fee=row["fee"],
                event_at=row["event_at"],
                instrument=self.config.instrument,
                venue="paper",
                fee_currency=self.config.instrument.split("/")[1],
            )


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    path = Path(os.environ["QTRADE_OPS_DB"])
    lock = Path(os.environ["QTRADE_PAPER_DB"]).with_suffix(".lock")
    config = load_config(Path(os.environ["QTRADE_PAPER_CONFIG"]))
    shutdown = Event()

    def stop(_signal: int, _frame: object) -> None:
        shutdown.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with lock.open("a") as owned:
        flock(owned, LOCK_EX | LOCK_NB)
        runner = Runner(
            path, config, PaperVenue(Path(os.environ["QTRADE_PAPER_DB"]), config.initial_cash)
        )
        feed = HourlyFeed(config.instrument, config.history_length)
        while not shutdown.is_set():
            try:
                snapshot = feed.sample(datetime.now(UTC))
            except (OSError, ValueError, DecimalException, KeyError, StopIteration):
                snapshot = None
            runner.cycle(datetime.now(UTC), snapshot)
            shutdown.wait(15)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
