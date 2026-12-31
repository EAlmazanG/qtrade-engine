import argparse
import csv
import json
import sys
from decimal import DecimalException
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile, ZipInfo

from qtrade_adapters.equities import (
    validate_symbols,
)
from qtrade_adapters.lean import parse_daily_trades
from qtrade_engine.equity_replay import EquitySession

from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member
from qtrade_research.equity_calendar import parse_calendar
from qtrade_research.equity_series import write_series


def load_equity_daily(raw: bytes, symbol: str) -> tuple[EquitySession, ...]:
    validate_symbols([symbol])
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("The daily equity bundle exceeds 16 MiB")
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if sorted(archive.namelist()) != ["manifest.json", "source.zip"]:
                raise ValueError("Expected a daily equity manifest and the original LEAN ZIP")
            metadata = json.loads(read_zip_member(archive, "manifest.json", MAX_BUNDLE_BYTES))
            source = read_zip_member(archive, "source.zip", MAX_BUNDLE_BYTES)
        sessions, splits, dividends = parse_calendar(metadata, symbol)
        member = f"{symbol.lower()}.csv"
        with ZipFile(BytesIO(source)) as archive:
            if archive.namelist() != [member]:
                raise ValueError("Expected one LEAN daily trade CSV matching the symbol")
            candles = parse_daily_trades(
                read_zip_member(archive, member, MAX_BUNDLE_BYTES), sessions
            )
        return tuple(
            EquitySession(s.day, (candle,), splits.get(s.day), tuple(dividends.get(s.day, ())))
            for s, candle in zip(sessions, candles, strict=True)
        )
    except (
        BadZipFile,
        DecimalException,
        KeyError,
        NotImplementedError,
        OSError,
        csv.Error,
    ) as error:
        raise ValueError("The daily equity bundle cannot be read") from error


def pack_equity_daily(source: bytes, manifest: bytes, symbol: str) -> bytes:
    if len(source) + len(manifest) > MAX_BUNDLE_BYTES:
        raise ValueError("The daily equity bundle exceeds 16 MiB")
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(ZipInfo("manifest.json"), manifest)
        archive.writestr(ZipInfo("source.zip"), source)
    raw = output.getvalue()
    load_equity_daily(raw, symbol)
    return raw


def main() -> int:
    parser = argparse.ArgumentParser(description="Pack an unadjusted LEAN daily equity archive")
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.data.open("rb") as data, args.manifest.open("rb") as manifest:
            raw = pack_equity_daily(
                data.read(MAX_BUNDLE_BYTES + 1),
                manifest.read(MAX_BUNDLE_BYTES + 1),
                args.instrument,
            )
        write_series(args.output, raw)
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
