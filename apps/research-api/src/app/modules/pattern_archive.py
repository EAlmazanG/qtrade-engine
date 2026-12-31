"""Register local price-only archives outside the execution data catalog."""

import argparse
from hashlib import sha256
from pathlib import Path

from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES
from qtrade_research.pattern_archive import read_history
from qtrade_research.pattern_lab import Sample
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import SessionLocal, lock_catalog
from app.modules.datasets.model import DatasetRecord, PatternFormat
from app.modules.datasets.storage import publish_equity_bundle


def unpack(raw: bytes) -> tuple[str, PatternFormat, list[Sample]]:
    history = read_history(raw)
    return history.symbol, history.format, history.samples


def register(db: Session, raw: bytes, *, allow_legacy_calendar: bool = False) -> str:
    history = read_history(raw)
    symbol, fmt, observations = history.symbol, history.format, history.samples
    digest = sha256(raw).hexdigest()
    key = sha256(f"{symbol}\n{fmt}\n{digest}".encode()).hexdigest()
    if (
        fmt in ("pattern-daily", "pattern-minute")
        and history.calendar_sha256 is None
        and not allow_legacy_calendar
        and db.get(DatasetRecord, key) is None
    ):
        raise ValueError("New equity histories require a calendar or --allow-legacy-calendar")
    lock_catalog(db)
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
    parser.add_argument(
        "--allow-legacy-calendar",
        action="store_true",
        help="Import unverified equity calendars for exploratory use only",
    )
    args = parser.parse_args()
    for path in args.files:
        with path.open("rb") as stream, SessionLocal.begin() as session:
            key = register(
                session,
                stream.read(MAX_BUNDLE_BYTES + 1),
                allow_legacy_calendar=args.allow_legacy_calendar,
            )
            print(path.name, key, flush=True)
