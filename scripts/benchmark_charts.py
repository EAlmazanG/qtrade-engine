"""Measure verified chart requests against synthetic hourly Parquet snapshots."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from app.db.base import Base
from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import publish_snapshot, register_instrument
from app.modules.runs.model import RunRecord
from app.modules.runs.router import get_candles
from benchmark_research import fixture
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def measure(db: Session, size: int) -> None:
    data = fixture(size)
    raw = f"synthetic-chart-v1:{size}".encode()
    key = sha256(raw).hexdigest()
    instrument = "BTC/EUR"
    register_instrument(db, instrument)
    db.add(
        DatasetRecord(
            id=key,
            sha256=key,
            instrument=instrument,
            source_format="kraken-ohlcvt",
            candle_count=size,
            first_opened_at=data.candles[0].opened_at.isoformat(),
            last_closed_at=data.candles[-1].closed_at.isoformat(),
        )
    )
    db.add(publish_snapshot(db, key, instrument, raw, data))
    db.add(
        RunRecord(
            id=key,
            dataset_id=key,
            status="completed",
            created_at="2000-01-01",
            parameters="{}",
            manifest=json.dumps({"dataset_sha256": key}),
        )
    )
    db.commit()
    del data

    digest = sha256()
    timings = []
    for i, width in enumerate((360, 360, 360, 90, 45, 720, 1440, 180, size)):
        start = 0 if width == size else size // 2 + i * 31
        db.expire_all()
        before = perf_counter()
        response = get_candles(key, db, start, start + width)
        timings.append(round((perf_counter() - before) * 1000, 2))
        digest.update(json.dumps(response, sort_keys=True).encode())
    print(
        json.dumps(
            {
                "bars": size,
                "first_ms": timings[0],
                "pan_zoom_median_ms": median(timings[1:-1]),
                "full_range_ms": timings[-1],
                "sha256": digest.hexdigest(),
            }
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=int, default=100000)
    size = parser.parse_args().bars
    if not 4096 <= size <= 1000000:
        parser.error("Choose between 4,096 and 1,000,000 bars")
    with TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{Path(folder) / 'chart.sqlite3'}")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            measure(db, size)
        engine.dispose()


if __name__ == "__main__":
    main()
