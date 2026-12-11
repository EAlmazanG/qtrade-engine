import argparse
import csv
import sys
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from statistics import median
from zipfile import BadZipFile, ZipFile

from qtrade_adapters.equities import MARKET_ZONE, Session, parse_timestamp, validate_symbols
from qtrade_adapters.lean import parse_minute_quote_openings, parse_minute_trades

from qtrade_research.backtest import encode_json
from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member

BPS = Decimal(10_000)


def _member(raw: bytes, symbol: str, session: Session, kind: str) -> bytes:
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("The LEAN archive exceeds 16 MiB")
    member = f"{session.day:%Y%m%d}_{symbol.lower()}_minute_{kind}.csv"
    with ZipFile(BytesIO(raw)) as archive:
        if archive.namelist() != [member]:
            raise ValueError(f"Expected one LEAN {kind} CSV for the selected symbol and date")
        return read_zip_member(archive, member, MAX_BUNDLE_BYTES)


def _distribution(values: list[Decimal]) -> dict[str, Decimal] | None:
    if not values:
        return None
    ordered = sorted(values)
    index_95 = (95 * len(ordered) + 99) // 100 - 1
    return {
        "median_bps": median(ordered),
        "p95_bps": ordered[index_95],
        "maximum_bps": ordered[-1],
    }


def profile(
    trades_raw: bytes, quotes_raw: bytes, symbol: str, session: Session
) -> dict[str, object]:
    validate_symbols([symbol])
    trades = parse_minute_trades(_member(trades_raw, symbol, session, "trade"), symbol, session)
    quotes = parse_minute_quote_openings(_member(quotes_raw, symbol, session, "quote"), session)
    spread: list[Decimal] = []
    buy: list[Decimal] = []
    sell: list[Decimal] = []
    outside: list[datetime] = []
    missing: list[datetime] = []
    incomplete: list[datetime] = []
    crossed: list[datetime] = []
    for trade in trades:
        stamp = trade.candle.opened_at
        opening = trade.candle.opening
        quote = quotes.get(stamp)
        if quote is None:
            missing.append(stamp)
            continue
        bid, ask = quote
        if bid == 0 or ask == 0:
            incomplete.append(stamp)
            continue
        if bid > ask:
            crossed.append(stamp)
            continue
        spread.append(BPS * 2 * (ask - bid) / (ask + bid))
        buy.append(BPS * (ask - opening) / opening)
        sell.append(BPS * (opening - bid) / opening)
        if not bid <= opening <= ask:
            outside.append(stamp)
    return {
        "schema_version": 1,
        "method": "lean-equity-minute-opening-comparison-v1",
        "symbol": symbol,
        "session_opened_at": session.opens_at,
        "session_closed_at": session.closes_at,
        "trade_archive_sha256": sha256(trades_raw).hexdigest(),
        "quote_archive_sha256": sha256(quotes_raw).hexdigest(),
        "observed_trade_minutes": len(trades),
        "paired_quote_minutes": len(spread),
        "missing_quotes": missing,
        "incomplete_quotes": incomplete,
        "crossed_quotes": crossed,
        "trade_open_outside_quote": outside,
        "full_spread": _distribution(spread),
        "buy_from_trade_open": _distribution(buy),
        "sell_from_trade_open": _distribution(sell),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare historical LEAN trade and quote openings")
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--trades", type=Path, required=True)
    parser.add_argument("--quotes", type=Path, required=True)
    parser.add_argument("--session-open", required=True)
    parser.add_argument("--session-close", required=True)
    args = parser.parse_args()
    try:
        opened, closed = map(parse_timestamp, (args.session_open, args.session_close))
        session = Session(opened.astimezone(MARKET_ZONE).date(), opened, closed)
        with args.trades.open("rb") as trades, args.quotes.open("rb") as quotes:
            result = profile(
                trades.read(MAX_BUNDLE_BYTES + 1),
                quotes.read(MAX_BUNDLE_BYTES + 1),
                args.instrument,
                session,
            )
    except (
        OSError,
        ValueError,
        ArithmeticError,
        csv.Error,
        BadZipFile,
        NotImplementedError,
    ) as error:
        print(
            encode_json({"code": "invalid_lean_opening_evidence", "error": str(error)}),
            file=sys.stderr,
        )
        return 2
    print(encode_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
