import argparse
import sys
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import median

from qtrade_adapters.lean_forex import HOUR, MAX_ARCHIVE_BYTES, parse_hourly_forex_quotes
from qtrade_adapters.lean_forex_calendar import MAX_CALENDAR_BYTES, expected_forex_quote_hours

from qtrade_research.backtest import encode_json


def profile(raw: bytes, pair: str, *, calendar: bytes | None = None) -> dict[str, object]:
    quotes = parse_hourly_forex_quotes(raw, pair)
    gaps = [right.opened_at - left.closed_at for left, right in pairwise(quotes)]
    spreads = [
        20_000 * (quote.ask.opening - quote.bid.opening) / (quote.ask.opening + quote.bid.opening)
        for quote in quotes
    ]
    report: dict[str, object] = {
        "schema_version": 1,
        "instrument": pair,
        "provider": "oanda",
        "source_format": "lean-oanda-fx-hourly-quote",
        "data_sha256": sha256(raw).hexdigest(),
        "first_opened_at": quotes[0].opened_at,
        "last_closed_at": quotes[-1].closed_at,
        "observed_hours": len(quotes),
        "gaps_between_observations": sum(gap >= HOUR for gap in gaps),
        "unobserved_calendar_hours": sum(gap // HOUR for gap in gaps),
        "positive_size_on_both_sides_hours": sum(
            quote.bid.last_size > 0 and quote.ask.last_size > 0 for quote in quotes
        ),
        "median_opening_spread_bps": median(spreads),
        "maximum_opening_spread_bps": max(spreads),
    }

    if calendar is not None:
        start, end = quotes[0].opened_at, quotes[-1].closed_at
        key, expected = expected_forex_quote_hours(calendar, pair, start, end)
        observed = {quote.opened_at for quote in quotes}
        outside = observed - expected
        report["calendar"] = {
            "sha256": sha256(calendar).hexdigest(),
            "entry": key,
            "scheduled_open_hours": len(expected),
            "unobserved_open_hours": len(expected - observed),
            "observed_outside_schedule_hours": len(outside),
            "unobserved_closed_hours": (end - start) // HOUR - len(expected) - len(outside),
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Profile local LEAN OANDA hourly bid and ask quotes"
    )
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--calendar", type=Path, help="Local LEAN market hours database")
    args = parser.parse_args()
    try:
        with args.data.open("rb") as source:
            raw = source.read(MAX_ARCHIVE_BYTES + 1)
        calendar = None
        if args.calendar is not None:
            with args.calendar.open("rb") as source:
                calendar = source.read(MAX_CALENDAR_BYTES + 1)
        result = profile(raw, args.instrument, calendar=calendar)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError) as error:
        print(
            encode_json({"code": "invalid_lean_forex_history", "error": str(error)}),
            file=sys.stderr,
        )
        return 2
    print(encode_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
