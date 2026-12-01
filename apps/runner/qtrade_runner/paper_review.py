import argparse
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, DecimalException, localcontext
from pathlib import Path

from qtrade_engine.backtest import Side

from qtrade_runner.runner import Configuration, load_config

HOUR = timedelta(hours=1)


def _hour(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Paper review bounds require explicit offsets")
    parsed = parsed.astimezone(UTC)
    if parsed.minute or parsed.second or parsed.microsecond:
        raise ValueError("Paper review bounds must align to UTC hours")
    return parsed


def _target(config: Configuration, values: list[str]) -> int | None:
    if config.moving_average is None:
        if len(values) != 1 or config.threshold is None:
            raise ValueError("Invalid threshold observation")
        return int(Decimal(values[0]) >= config.threshold)
    if not values:
        return None
    if len(values) != config.history_length:
        raise ValueError("Invalid paper moving average observation")
    strategy = config.moving_average.start()
    target = 0
    for value in values:
        target = strategy.target_close(Decimal(value))
    return target


def review(path: Path, config: Configuration, start: datetime, end: datetime) -> dict[str, object]:
    first, last = _hour(start.isoformat()), _hour(end.isoformat())
    if last <= first or not config.research_evidence:
        raise ValueError("Use an evidence-linked paper configuration and an increasing date range")

    observed: set[datetime] = set()
    decisions: Counter[str] = Counter()
    mismatches: Counter[str] = Counter()
    unmatched: Counter[str] = Counter()
    first_issues: list[dict[str, object]] = []
    cost_total = Decimal(0)
    filled = 0
    matched = 0
    max_feed_lag = max_decision_lag = 0

    with (
        closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as database,
        localcontext(Context(prec=34)),
    ):
        database.row_factory = sqlite3.Row
        rows = database.execute(
            """
            SELECT j.payload, j.time, o.status AS order_status, e.event_at, e.side,
                   e.quantity, e.price, e.fee
            FROM journal AS j
            LEFT JOIN orders AS o ON o.id = json_extract(j.payload, '$.order_id')
            LEFT JOIN executions AS e ON e.order_id = o.id
            WHERE j.kind = 'paper_observation' AND j.reference = ?
                AND json_extract(j.payload, '$.open_at') >= ?
                AND json_extract(j.payload, '$.open_at') < ?
            ORDER BY j.id
            """,
            (config.id, first.isoformat(), last.isoformat()),
        )
        for row in rows:
            observation = json.loads(row["payload"])
            opened = _hour(observation["open_at"])
            if opened in observed:
                raise ValueError("Duplicate opening in the paper evidence")
            observed.add(opened)
            reason = observation["decision"]
            decisions[reason] += 1
            max_feed_lag = max(max_feed_lag, observation["observed_delay_ms"])
            max_decision_lag = max(max_decision_lag, observation["decision_delay_ms"])
            target = _target(config, observation["closing_prices"])
            issues = []
            received = datetime.fromisoformat(observation["observed_at"])
            decided = datetime.fromisoformat(row["time"])
            if (
                _hour(observation["closed_at"]) != opened
                or int((received - opened).total_seconds() * 1000)
                != observation["observed_delay_ms"]
                or int((decided - opened).total_seconds() * 1000)
                != observation["decision_delay_ms"]
                or not opened <= received <= decided
            ):
                issues.append("timing")
            if target != observation["target"]:
                issues.append("target")
            if reason == "signal":
                position = Decimal(observation["position"])
                if target is None or target == int(position > 0):
                    issues.append("signal")
                if row["event_at"] is None:
                    unmatched[row["order_status"] or "no_intent"] += 1
                elif target is not None:
                    filled += 1
                    side: Side = "buy" if target else "sell"
                    quantity = config.order_quantity if target else position
                    opening = Decimal(observation["opening"])
                    price = config.costs.execution_price(opening, side)
                    fee = config.costs.commission(quantity * price)
                    if (
                        datetime.fromisoformat(row["event_at"]) != opened
                        or row["side"] != side
                        or Decimal(row["quantity"]) != quantity
                        or Decimal(row["price"]) != price
                        or Decimal(row["fee"]) != fee
                    ):
                        issues.append("execution")
                    if not issues:
                        matched += 1
                    quantity = Decimal(row["quantity"])
                    direction = 1 if row["side"] == "buy" else -1
                    cost_total += Decimal(row["fee"]) + direction * quantity * (
                        Decimal(row["price"]) - opening
                    )
            if issues:
                mismatches.update(issues)
                if len(first_issues) < 20:
                    first_issues.append({"open_at": opened.isoformat(), "fields": issues})

    expected = (last - first) // HOUR
    return {
        "config_id": config.id,
        "instrument": config.instrument,
        "research_evidence": config.research_evidence,
        "start": first.isoformat(),
        "end": last.isoformat(),
        "expected_hours": expected,
        "observed_hours": len(observed),
        "missing_hours": expected - len(observed),
        "decisions": dict(decisions),
        "executions_reviewed": filled,
        "matched_executions": matched,
        "unmatched_signals": dict(unmatched),
        "mismatches": dict(mismatches),
        "first_issues": first_issues,
        "total_recorded_friction": str(cost_total),
        "currency": config.instrument.split("/")[1],
        "max_feed_lag_ms": max_feed_lag if observed else None,
        "max_decision_lag_ms": max_decision_lag if observed else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Review a supervised paper period")
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--start", type=_hour, required=True)
    parser.add_argument("--end", type=_hour, required=True)
    args = parser.parse_args()
    try:
        report = review(args.ledger, load_config(args.config), args.start, args.end)
    except (OSError, ValueError, DecimalException, KeyError, TypeError, sqlite3.Error) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
