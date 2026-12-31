"""Verify active development histories and emit optimistic per-clock capacity as JSON lines."""

import json
from datetime import datetime

from qtrade_research.pattern_archive import SESSION_ARCHIVES
from qtrade_research.pattern_capacity import capacity
from qtrade_research.pattern_robustness import DEFAULT_SCAN
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.series_catalog import describe
from app.modules.datasets.storage import read_hourly_source
from app.modules.pattern_worker import load_samples


def audit(db: Session, row: DatasetRecord) -> dict[str, object]:
    calendars: dict[str, str | None] = {}
    samples = load_samples(db, row, calendars)
    if row.source_format.startswith("kraken-"):
        read_hourly_source(db, row)
    if (
        len(samples) != row.candle_count
        or not samples
        or samples[0].bar.opened_at != datetime.fromisoformat(row.first_opened_at)
        or samples[-1].bar.closed_at != datetime.fromisoformat(row.last_closed_at)
    ):
        raise ValueError(f"History manifest mismatch: {row.id}")
    longest = current = breaks = 0
    for i, sample in enumerate(samples):
        if i and sample.reset:
            breaks += 1
            current = 0
        current += 1
        longest = max(longest, current)
    view = describe(db, [row])[0]
    return {
        **view.model_dump(mode="json"),
        "breaks": breaks,
        "longest_segment": longest,
        "calendar_missing": row.source_format in SESSION_ARCHIVES and not calendars.get(row.id),
        **capacity(row.source_format, {row.instrument: len(samples)}, (), 1, DEFAULT_SCAN, []),
    }


if __name__ == "__main__":
    with SessionLocal() as db:
        records = select(DatasetRecord).where(DatasetRecord.archived.is_(False))
        for row in db.scalars(records.order_by(DatasetRecord.instrument, DatasetRecord.id)):
            print(json.dumps(audit(db, row)), flush=True)
