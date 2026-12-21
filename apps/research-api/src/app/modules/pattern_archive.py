"""Register local price-only archives outside the execution data catalog."""

import argparse
import csv
import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile

from qtrade_engine.backtest import Candle
from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member
from qtrade_research.pattern_lab import Sample
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.modules.datasets.model import DatasetRecord, PatternFormat
from app.modules.datasets.storage import publish_equity_bundle


def unpack(raw: bytes) -> tuple[str, PatternFormat, list[Sample]]:
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("Oversized history")
    with ZipFile(BytesIO(raw)) as z:
        if sorted(z.namelist()) != ["bars.csv", "metadata.json"]:
            raise ValueError("Invalid archive")
        meta = json.loads(read_zip_member(z, "metadata.json", 4096))
        rows = read_zip_member(z, "bars.csv", 32 * 1024 * 1024).decode("ascii")
    symbol, fmt = meta["symbol"], meta["format"]
    if (
        not re.fullmatch(r"[A-Z0-9^][A-Z0-9./-]{0,15}", symbol)
        or fmt not in ("pattern-daily", "pattern-hourly")
        or not meta["source"]
        or not re.fullmatch("[a-f0-9]{64}", meta["sha256"])
    ):
        raise ValueError("Invalid history metadata")
    daily = fmt == "pattern-daily"
    samples: list[Sample] = []
    now = datetime.now(UTC)
    for index, row in enumerate(csv.reader(StringIO(rows), strict=True)):
        if len(row) != 8 or index >= 250000 or row[7] not in ("0", "1"):
            raise ValueError("Invalid observation")
        start, end = (datetime.fromtimestamp(int(v), UTC) for v in row[:2])
        previous = samples[-1].bar.closed_at if samples else None
        if end > now or end <= start or (previous and start < previous):
            raise ValueError("Expected ordered closed observations")
        reset = row[7] == "1"
        if daily:
            if (
                start.date() != end.date()
                or start.weekday() > 4
                or (previous and previous.date() == start.date())
            ):
                raise ValueError("Invalid daily session")
            reset = reset or bool(previous and (start.date() - previous.date()).days > 4)
        else:
            if start.minute or start.second or end - start != timedelta(hours=1):
                raise ValueError("Invalid hourly interval")
            reset = reset or bool(previous and start != previous)
        candle = Candle(start, end, *map(Decimal, row[2:7]))
        if not daily and candle.volume <= 0:
            raise ValueError("Missing hourly volume")
        samples.append(Sample(candle, 0 if daily else start.hour, False, reset, daily))
    if len(samples) < 2:
        raise ValueError("Empty history")
    return symbol, fmt, samples


def register(db: Session, raw: bytes) -> str:
    symbol, fmt, observations = unpack(raw)
    digest = sha256(raw).hexdigest()
    key = sha256(f"{symbol}\n{fmt}\n{digest}".encode()).hexdigest()
    publish_equity_bundle(db, key, raw)
    db.execute(
        insert(DatasetRecord)
        .values(
            id=key,
            instrument=symbol,
            source_format=fmt,
            sha256=digest,
            candle_count=len(observations),
            first_opened_at=observations[0].bar.opened_at.isoformat(),
            last_closed_at=observations[-1].bar.closed_at.isoformat(),
        )
        .on_conflict_do_nothing()
    )
    return key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    for path in parser.parse_args().files:
        with path.open("rb") as stream, SessionLocal.begin() as session:
            print(path.name, register(session, stream.read(MAX_BUNDLE_BYTES + 1)), flush=True)
