import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import call, patch

from qtrade_adapters.kraken import PAPER_MAX_LOOKBACK, load_hourly
from qtrade_engine.backtest import Candle, CloseThreshold, ExecutionCosts, run_backtest
from qtrade_engine.moving_average import MovingAverage
from qtrade_runner.feed import HourlyFeed, Snapshot, decode_snapshot, latest_hour
from qtrade_runner.paper_protocol import PaperProtocol, read_protocol
from qtrade_runner.paper_review import review, review_protocol
from qtrade_runner.runner import Configuration, Runner, load_config
from qtrade_runner.store import audit, connect, migrate
from qtrade_runner.venue import Order, Outcome, PaperVenue

FIXTURE = Path(__file__).parents[1] / "fixtures/hourly-backtest.csv"
HOUR = timedelta(hours=1)


class AmbiguousVenue:
    def __init__(self, venue: PaperVenue) -> None:
        self.venue = venue
        self.submissions = 0

    def balance(self) -> tuple[Decimal, Decimal]:
        return self.venue.balance()

    def lookup(self, order_id: str) -> Outcome | None:
        return self.venue.lookup(order_id)

    def submit(self, order: Order) -> Outcome:
        self.submissions += 1
        self.venue.submit(order)
        raise TimeoutError


class PaperRunnerTest(TestCase):
    def setUp(self) -> None:
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "operations.sqlite3"
        self.venue_path = Path(scratch.name) / "paper.sqlite3"
        self.config = Configuration(
            "BTC/EUR",
            Decimal(100),
            Decimal(2),
            Decimal(1000),
            Decimal(300),
            Decimal(100),
            ExecutionCosts(Decimal(50), Decimal(1), Decimal(100), Decimal(50)),
        )
        self.venue = PaperVenue(self.venue_path, self.config.initial_cash)
        self.runner = Runner(self.path, self.config, self.venue)
        self.candles = load_hourly(FIXTURE.read_bytes(), "BTC/EUR", "kraken-ohlcvt").candles

    def test_existing_account_recovers_instrument_only_from_verified_configuration(self) -> None:
        with connect(self.path) as db, db:
            db.execute("ALTER TABLE bot DROP COLUMN instrument")
            db.execute("UPDATE bot SET cash='966', quantity='1'")
        migrate(self.path)
        with self.assertRaises(ValueError):
            Runner(self.path, replace(self.config, instrument="ETH/EUR"), self.venue)
        with connect(self.path) as db:
            self.assertIsNone(db.execute("SELECT instrument FROM bot").fetchone()[0])
        Runner(self.path, self.config, self.venue)
        with connect(self.path) as db:
            account = db.execute("SELECT instrument,cash,quantity FROM bot").fetchone()
        self.assertEqual(tuple(account), ("BTC/EUR", "966", "1"))

    def command(self, action: str, number: int) -> str:
        identifier = f"{number:064x}"
        with connect(self.path) as db, db:
            db.execute(
                "INSERT INTO commands VALUES (?,?,?,'2026-01-01T00:00:00Z','queued',NULL)",
                (identifier, action, "operator-test"),
            )
        return identifier

    def quote(self, index: int) -> Snapshot:
        closed = self.candles[index]
        next_bar = self.candles[index + 1]
        return Snapshot(
            closed, next_bar.opened_at, next_bar.opening, next_bar.opening, next_bar.opened_at
        )

    def test_next_open_matches_reference_account_and_deduplicates(self) -> None:
        self.command("resume", 1)
        for index in range(2):
            quote = self.quote(index)
            self.runner.cycle(quote.observed_at, quote)
            self.runner.cycle(quote.observed_at, quote)
        assert self.config.threshold is not None
        reference = run_backtest(
            self.candles,
            CloseThreshold(self.config.threshold),
            self.config.costs,
            initial_cash=self.config.initial_cash,
            order_quantity=self.config.order_quantity,
        )
        self.assertEqual(self.venue.balance(), (reference.cash, reference.quantity))
        with connect(self.path) as db:
            prices = db.execute("SELECT price,fee FROM orders ORDER BY event_at").fetchall()
            self.assertEqual(
                [tuple(row) for row in prices],
                [(str(fill.price), str(fill.commission)) for fill in reference.fills],
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM journal WHERE kind='signal'").fetchone()[0], 2
            )

    def test_moving_average_matches_replay_and_survives_restart(self) -> None:
        strategy = MovingAverage(1, 2)
        evidence = {
            "candidate_id": "a" * 64,
            "evaluation_id": "b" * 64,
            "source_experiment_id": "c" * 64,
        }
        config = replace(
            self.config, threshold=None, moving_average=strategy, research_evidence=evidence
        )
        self.path = self.path.with_name("moving.sqlite3")
        runner = Runner(self.path, config, self.venue)
        first = self.candles[0]
        prior = replace(
            first, opened_at=first.opened_at - HOUR, closed_at=first.opened_at, closing=Decimal(98)
        )
        self.command("resume", 1)
        first_quote = replace(self.quote(0), history=(prior, first))
        runner.cycle(first_quote.observed_at, first_quote)
        restarted = Runner(self.path, config, self.venue)
        restarted.cycle(first_quote.observed_at, first_quote)
        second = replace(self.quote(1), history=self.candles[:2])
        restarted.cycle(second.observed_at, second)
        reference = run_backtest(
            self.candles,
            strategy.start(),
            config.costs,
            initial_cash=config.initial_cash,
            order_quantity=config.order_quantity,
            warmup=(prior,),
        )
        self.assertEqual(self.venue.balance(), (reference.cash, reference.quantity))
        with connect(self.path) as db:
            rows = db.execute("SELECT price,fee FROM orders ORDER BY event_at").fetchall()
            self.assertEqual(
                [tuple(row) for row in rows],
                [(str(fill.price), str(fill.commission)) for fill in reference.fills],
            )
            self.assertEqual(len(rows), 2)
            signal = db.execute("SELECT payload FROM journal WHERE kind='signal'").fetchone()
            payload = json.loads(signal[0])
            self.assertEqual(payload["strategy"], "moving-average")
            self.assertEqual(payload["research_evidence"], evidence)
        first_open = first_quote.open_time
        summary = review(self.path, config, first_open, first_open + HOUR * 3)
        self.assertEqual(summary["observed_hours"], 2)
        self.assertEqual(summary["missing_hours"], 1)
        self.assertEqual(summary["matched_executions"], 2)
        self.assertEqual(summary["mismatches"], {})
        self.assertEqual(Decimal(str(summary["total_recorded_friction"])), reference.total_cost)
        protocol = PaperProtocol(
            config.id,
            first_open - HOUR,
            first_open,
            first_open + HOUR * 3,
            Decimal("0.60"),
            2,
            1000,
            1000,
        )
        protocol_file = self.path.with_name("protocol.json")
        protocol_file.write_text(json.dumps(protocol.document()))
        loaded = read_protocol(protocol_file)
        pending = review_protocol(self.path, config, loaded, as_of=first_open + 2 * HOUR)
        accepted = review_protocol(self.path, config, loaded, as_of=protocol.end)
        self.assertEqual(pending["acceptance"]["status"], "collecting")
        self.assertEqual(accepted["acceptance"]["status"], "accepted")
        self.assertEqual(accepted["acceptance"]["usable_decision_hours"], 2)
        with self.assertRaisesRegex(ValueError, "different bot"):
            review_protocol(self.path, self.config, loaded, as_of=protocol.end)
        altered = {**protocol.document(), "minimum_matched_executions": 1}
        protocol_file.write_text(json.dumps(altered))
        with self.assertRaisesRegex(ValueError, "identity"):
            read_protocol(protocol_file)
        with connect(self.path) as db, db:
            db.execute("UPDATE executions SET price='1' WHERE side='sell'")
        changed = review(self.path, config, first_open, first_open + HOUR * 3)
        self.assertEqual(changed["mismatches"], {"execution": 1})
        self.assertEqual(changed["matched_executions"], 1)
        rejected = review_protocol(self.path, config, loaded, as_of=protocol.end)
        self.assertEqual(rejected["acceptance"]["status"], "rejected")
        self.assertFalse(rejected["acceptance"]["checks"]["replay_parity"])

    def test_incomplete_closed_history_prevents_resume(self) -> None:
        config = replace(self.config, threshold=None, moving_average=MovingAverage(1, 2))
        self.path = self.path.with_name("warming.sqlite3")
        runner = Runner(self.path, config, self.venue)
        resume = self.command("resume", 1)
        quote = self.quote(0)
        runner.cycle(quote.observed_at, replace(quote, history=(quote.closed,)))
        with connect(self.path) as db:
            self.assertEqual(
                tuple(db.execute("SELECT mode,status FROM bot").fetchone()),
                ("paused", "warming_up"),
            )
            self.assertEqual(
                db.execute("SELECT outcome FROM commands WHERE id=?", (resume,)).fetchone()[0],
                "warming_up",
            )
            self.assertEqual(db.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)

    def test_reads_moving_average_configuration_and_preserves_legacy_identity(self) -> None:
        path = self.path.with_name("bot.json")
        raw = json.loads(FIXTURE.with_name("paper-operations-config.json").read_bytes())
        path.write_text(json.dumps(raw))
        self.assertEqual(
            load_config(path).id,
            sha256(json.dumps(raw, separators=(",", ":"), sort_keys=True).encode()).hexdigest(),
        )
        raw["moving_average"] = {"fast_period": 6, "slow_period": 24}
        path.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError, "exactly one"):
            load_config(path)
        del raw["threshold"]
        path.write_text(json.dumps(raw))
        config = load_config(path)
        self.assertEqual(config.moving_average, MovingAverage(6, 24))
        self.assertEqual(config.history_length, 24)
        raw["moving_average"]["slow_period"] = PAPER_MAX_LOOKBACK
        path.write_text(json.dumps(raw))
        self.assertEqual(load_config(path).history_length, 719)
        raw["moving_average"]["slow_period"] += 1
        path.write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError, "exceeds the supported feed lookback"):
            load_config(path)

    def test_accepted_then_timeout_is_reconciled_without_resubmission(self) -> None:
        self.command("resume", 1)
        quote = self.quote(0)
        ambiguous = AmbiguousVenue(self.venue)
        Runner(self.path, self.config, ambiguous).cycle(quote.observed_at, quote)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT status FROM orders").fetchone()[0], "unknown")

        resumed = Runner(self.path, self.config, ambiguous)
        resumed.cycle(quote.observed_at + timedelta(seconds=15), quote)
        resumed.cycle(quote.observed_at + timedelta(seconds=30), quote)
        self.assertEqual(ambiguous.submissions, 1)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT status FROM orders").fetchone()[0], "filled")

    def test_restart_invalidates_heartbeat_until_first_cycle(self) -> None:
        quote = self.quote(0)
        self.command("resume", 1)
        self.runner.cycle(quote.observed_at, quote)
        resumed = Runner(self.path, self.config, self.venue)
        with connect(self.path) as db:
            state = db.execute("SELECT mode,status,heartbeat FROM bot").fetchone()
            self.assertEqual(tuple(state), ("running", "starting", None))
        resumed.cycle(quote.observed_at + timedelta(seconds=1), quote)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM executions").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT status FROM bot").fetchone()[0], "ready")

    def test_partial_fill_never_advances_successful_reconciliation(self) -> None:
        class PartialVenue(PaperVenue):
            def balance(self) -> tuple[Decimal, Decimal]:
                return Decimal("949"), Decimal("0.5")

            def lookup(self, order_id: str) -> Outcome:
                return Outcome("partial", Decimal("949"), Decimal("0.5"))

        quote = self.quote(0)
        self.runner.cycle(quote.observed_at, quote)
        with connect(self.path) as db, db:
            db.execute(
                "INSERT INTO orders VALUES ('pending','buy','2','100','1',?,'intent')",
                (quote.open_time.isoformat(),),
            )
        resume = self.command("resume", 1)
        resumed = Runner(
            self.path, self.config, PartialVenue(self.venue_path, self.config.initial_cash)
        )
        resumed.cycle(quote.observed_at + timedelta(seconds=15), quote)
        with connect(self.path) as db:
            state = db.execute("SELECT status,last_reconciled FROM bot").fetchone()
            self.assertEqual(
                tuple(state), ("reconciliation_required", quote.observed_at.isoformat())
            )
            outcome = db.execute("SELECT outcome FROM commands WHERE id=?", (resume,)).fetchone()
            self.assertEqual(outcome[0], "reconciliation_required")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM executions").fetchone()[0], 0)

    def test_stale_feed_rejects_resume_and_pause_preserves_position(self) -> None:
        first = self.command("resume", 1)
        quote = self.quote(0)
        self.runner.cycle(quote.observed_at, None)
        self.command("resume", 2)
        self.runner.cycle(quote.observed_at, quote)
        self.command("pause", 3)
        self.command("cancel_pending", 4)
        quote = self.quote(1)
        self.runner.cycle(quote.observed_at, quote)
        self.assertEqual(self.venue.balance()[1], Decimal(2))
        with connect(self.path) as db:
            self.assertEqual(
                db.execute("SELECT outcome FROM commands WHERE id=?", (first,)).fetchone()[0],
                "stale_feed",
            )
            self.assertEqual(db.execute("SELECT mode FROM bot").fetchone()[0], "paused")
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0], 1)

        self.command("close_position", 5)
        self.runner.cycle(quote.observed_at + timedelta(seconds=15), quote)
        self.assertEqual(self.venue.balance()[1], 0)

    def test_manual_close_acknowledges_recovered_fill_once(self) -> None:
        quote = self.quote(0)
        self.command("resume", 1)
        self.runner.cycle(quote.observed_at, quote)
        self.command("pause", 2)
        identifier = self.command("close_position", 3)
        ambiguous = AmbiguousVenue(self.venue)
        runner = Runner(self.path, self.config, ambiguous)
        runner.cycle(quote.observed_at + timedelta(seconds=1), quote)
        with connect(self.path) as db:
            command = db.execute("SELECT status FROM commands WHERE id=?", (identifier,)).fetchone()
            self.assertEqual(command[0], "queued")
        runner.cycle(quote.observed_at + timedelta(seconds=2), quote)
        self.assertEqual(ambiguous.submissions, 1)
        self.assertEqual(self.venue.balance()[1], 0)
        with connect(self.path) as db:
            command = db.execute("SELECT status FROM commands WHERE id=?", (identifier,)).fetchone()
            self.assertEqual(command[0], "applied")

    def test_missed_open_and_reconnect_gap_are_audited_without_catchup_orders(self) -> None:
        self.command("resume", 1)
        first = self.quote(0)
        late = first.observed_at + timedelta(minutes=5)
        self.runner.cycle(late, replace(first, observed_at=late))
        candle = Candle(
            first.open_time + 2 * HOUR,
            first.open_time + 3 * HOUR,
            Decimal(110),
            Decimal(110),
            Decimal(110),
            Decimal(110),
            Decimal(1),
        )
        next_open = candle.closed_at
        quote = Snapshot(candle, next_open, Decimal(110), Decimal(110), next_open)
        self.runner.cycle(next_open, quote)
        with connect(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0], 0)
            self.assertEqual(
                [
                    row[0]
                    for row in db.execute(
                        "SELECT kind FROM journal "
                        "WHERE kind IN ('missed_open','feed_gap') ORDER BY id"
                    )
                ],
                ["missed_open", "feed_gap"],
            )

    def test_notional_and_ledger_divergence_block_new_exposure(self) -> None:
        other_path = self.path.with_name("limit.sqlite3")
        limited = Runner(other_path, replace(self.config, max_notional=Decimal(100)), self.venue)
        with connect(other_path) as db, db:
            db.execute("UPDATE bot SET mode='running'")
        quote = self.quote(0)
        limited.cycle(quote.observed_at, quote)
        self.assertEqual(self.venue.balance()[1], 0)
        with connect(self.path) as db, db:
            db.execute("UPDATE bot SET cash='999',mode='running'")
        self.runner.cycle(quote.observed_at, quote)
        with connect(self.path) as db:
            self.assertEqual(
                db.execute("SELECT status FROM bot").fetchone()[0], "reconciliation_required"
            )
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0], 0)

    def test_feed_protects_against_unclosed_lookahead_and_stale_snapshot(self) -> None:
        epoch = int(self.candles[1].opened_at.timestamp())
        raw = json.dumps(
            {
                "error": [],
                "result": {
                    "last": epoch,
                    "XXBTZEUR": [
                        [epoch - 3600, "95", "101", "95", "101", "99", "10", 2],
                        [epoch, "103", "120", "90", "110", "100", "5", 2],
                    ],
                },
            }
        ).encode()
        now = datetime.fromtimestamp(epoch, UTC)
        snapshot = decode_snapshot(raw, "BTC/EUR", now)
        self.assertEqual(snapshot.closed.closing, 101)
        self.assertEqual(snapshot.opening, 103)
        with self.assertRaisesRegex(ValueError, "current UTC hour"):
            decode_snapshot(raw, "BTC/EUR", now + HOUR)

    def test_empty_kraken_hours_block_quoted_orders_and_reset_warmup(self) -> None:
        now = self.quote(0).observed_at
        epoch = int(now.timestamp())
        rows = [
            [epoch - hours * 3600, "100", "100", "100", "100", "100", "1", 1]
            for hours in (3, 2, 1, 0)
        ]
        payload = {"error": [], "result": {"last": epoch, "XXBTZEUR": rows}}
        for index in (-1, -2):
            rows[index][-2:] = ["0", 0]
            with self.assertRaisesRegex(ValueError, "needs observed trades"):
                decode_snapshot(json.dumps(payload).encode(), "BTC/EUR", now)
            rows[index][-2:] = ["1", 1]

        rows[-3][-2:] = ["0", 0]
        recovered = decode_snapshot(json.dumps(payload).encode(), "BTC/EUR", now)
        self.assertEqual(recovered.history, (recovered.closed,))
        self.assertEqual(recovered.closed.closed_at, now)
        self.assertEqual(recovered.opening, Decimal("100"))

    def test_feed_requests_capacity_without_committing_the_open_bar(self) -> None:
        now = self.quote(0).observed_at
        epoch = int(now.timestamp())
        rows = [
            [epoch - hours * 3600, "100", "100", "100", "100", "100", "1", 1]
            for hours in range(PAPER_MAX_LOOKBACK, 0, -1)
        ]
        rows.append([epoch, "120", "140", "120", "135", "130", "2", 2])
        raw = json.dumps({"error": [], "result": {"last": epoch, "XXBTZEUR": rows}}).encode()
        with (
            patch("qtrade_runner.feed.datetime", wraps=datetime) as clock,
            patch("qtrade_runner.feed.urlopen") as open_url,
        ):
            clock.now.return_value = now
            open_url.return_value.__enter__.return_value.read.return_value = raw
            snapshot = latest_hour("BTC/EUR", PAPER_MAX_LOOKBACK)
            self.assertIn(f"since={epoch - 720 * 3600}", open_url.call_args.args[0])
        self.assertEqual(len(snapshot.history), 719)
        self.assertEqual(snapshot.history[0].opened_at, now - 719 * HOUR)
        self.assertEqual((snapshot.closed.closing, snapshot.latest), (100, 135))

    def test_feed_reuses_matching_history_and_refreshes_for_revisions_and_new_hours(self) -> None:
        full = replace(self.quote(1), history=self.candles[:2])
        first = full.history[0]
        earlier = replace(first, opened_at=first.opened_at - HOUR, closed_at=first.opened_at)
        full = replace(full, history=(earlier, *full.history))
        short = replace(full, history=full.history[-2:], latest=Decimal(102))
        revised = replace(short.history[0], volume=short.history[0].volume + 1)
        changed = replace(short, history=(revised, short.closed))
        refreshed = replace(changed, history=(earlier, *changed.history))
        later = full.open_time + HOUR
        next_hour = Snapshot(self.candles[-1], later, Decimal(95), Decimal(95), later, self.candles)
        feed = HourlyFeed("BTC/EUR", 3)
        with patch(
            "qtrade_runner.feed.latest_hour",
            side_effect=(full, short, changed, refreshed, next_hour),
        ) as fetch:
            self.assertEqual(feed.sample(full.open_time), full)
            matched = feed.sample(full.open_time + timedelta(seconds=15))
            self.assertEqual(matched.history, full.history)
            self.assertEqual(matched.latest, Decimal(102))
            self.assertEqual(feed.sample(full.open_time + timedelta(seconds=30)), refreshed)
            self.assertEqual(feed.sample(later), next_hour)
            self.assertEqual(
                fetch.call_args_list,
                [
                    call("BTC/EUR", 3),
                    call("BTC/EUR"),
                    call("BTC/EUR"),
                    call("BTC/EUR", 3),
                    call("BTC/EUR", 3),
                ],
            )


class ExecutionProjectionTest(TestCase):
    def test_legacy_and_new_fills_project_once_and_roll_back_with_journal(self) -> None:
        fill = {
            "venue": "paper",
            "event_at": "2026-01-01T00:00:00+00:00",
            "instrument": "BTC/EUR",
            "side": "buy",
            "quantity": "0.000100",
            "price": "12345.670000",
            "fee": "0.003000",
            "fee_currency": "EUR",
        }
        with TemporaryDirectory() as root:
            path = Path(root) / "operations.sqlite3"
            migrate(path)
            with connect(path) as db, db:
                db.execute("DROP TRIGGER project_execution")
                db.execute("DROP TABLE executions")
                audit(db, fill["event_at"], "order_filled", "old", **fill)

            migrate(path)
            migrate(path)
            with connect(path) as db:
                with db:
                    audit(db, fill["event_at"], "order_filled", "new", **fill)
                    audit(db, fill["event_at"], "order_rejected", "rejected", **fill)
                with self.assertRaises(RuntimeError), db:
                    audit(db, fill["event_at"], "order_filled", "rolled-back", **fill)
                    raise RuntimeError
                rows = db.execute(
                    "SELECT order_id,quantity,price,fee,price_currency FROM executions "
                    "ORDER BY journal_id"
                ).fetchall()
                self.assertEqual(
                    [tuple(row) for row in rows],
                    [
                        ("old", "0.000100", "12345.670000", "0.003000", "EUR"),
                        ("new", "0.000100", "12345.670000", "0.003000", "EUR"),
                    ],
                )
