import argparse
import sys
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import median

from qtrade_adapters.lean_forex import HOUR, MAX_ARCHIVE_BYTES, parse_hourly_forex_quotes

from qtrade_research.backtest import encode_json


def profile(raw: bytes, pair: str) -> dict[str, object]:
    quotes = parse_hourly_forex_quotes(raw, pair)
    gaps = [right.opened_at - left.closed_at for left, right in pairwise(quotes)]
    spreads = [
        20_000 * (quote.ask.opening - quote.bid.opening) / (quote.ask.opening + quote.bid.opening)
        for quote in quotes
    ]
    return {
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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Profile local LEAN OANDA hourly bid and ask quotes"
    )
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.data.open("rb") as source:
            raw = source.read(MAX_ARCHIVE_BYTES + 1)
        result = profile(raw, args.instrument)
    except (OSError, ValueError, ArithmeticError) as error:
        print(
            encode_json({"code": "invalid_lean_forex_history", "error": str(error)}),
            file=sys.stderr,
        )
        return 2
    print(encode_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
