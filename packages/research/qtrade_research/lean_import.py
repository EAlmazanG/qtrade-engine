import argparse
import csv
import sys
from datetime import UTC, datetime
from decimal import DecimalException
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile, ZipInfo

from qtrade_adapters.equities import MARKET_ZONE, Session, parse_timestamp, validate_symbols
from qtrade_adapters.lean import parse_minute_trades

from qtrade_research.alpaca_evidence import Snapshot, write_snapshot
from qtrade_research.backtest import encode_json
from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member
from qtrade_research.equity_series import write_series
from qtrade_research.equity_snapshot import MEMBERS


def import_lean_session(raw: bytes, symbol: str, session: Session, imported_at: datetime) -> bytes:
    validate_symbols([symbol])
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("The LEAN archive exceeds 16 MiB")
    if imported_at < session.closes_at:
        raise ValueError("Import time must be after the session is complete")
    member = f"{session.day:%Y%m%d}_{symbol.lower()}_minute_trade.csv"
    with ZipFile(BytesIO(raw)) as archive:
        if archive.namelist() != [member]:
            raise ValueError("Expected one LEAN trade CSV matching the symbol and market date")
        source = read_zip_member(archive, member, MAX_BUNDLE_BYTES)
    observations = parse_minute_trades(source, symbol, session)
    snapshot = Snapshot(
        session,
        "lean-us-equity",
        "history",
        (symbol,),
        observations,
        imported_at,
        imported_at,
        provider="quantconnect",
        source_sha256=sha256(raw).hexdigest(),
    )
    output = BytesIO()
    with TemporaryDirectory() as temporary, ZipFile(output, "w") as archive:
        folder = Path(temporary) / "snapshot"
        write_snapshot(folder, snapshot)
        for name in MEMBERS:
            archive.writestr(ZipInfo(name), (folder / name).read_bytes())
    return output.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Import raw LEAN US equity minute trade history")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--session-open", required=True)
    parser.add_argument("--session-close", required=True)
    parser.add_argument("--imported-at")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        opened_at, closed_at = map(parse_timestamp, (args.session_open, args.session_close))
        session = Session(opened_at.astimezone(MARKET_ZONE).date(), opened_at, closed_at)
        imported_at = (
            parse_timestamp(args.imported_at) if args.imported_at is not None else datetime.now(UTC)
        )
        with args.data.open("rb") as source:
            raw = source.read(MAX_BUNDLE_BYTES + 1)
        converted = import_lean_session(raw, args.instrument, session, imported_at)
        write_series(args.output, converted)
    except (
        BadZipFile,
        ValueError,
        OSError,
        DecimalException,
        csv.Error,
        NotImplementedError,
    ) as error:
        print(encode_json({"code": "invalid_lean_history", "error": str(error)}), file=sys.stderr)
        return 2
    print(encode_json({"sha256": sha256(converted).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
