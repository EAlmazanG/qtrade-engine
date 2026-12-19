from hashlib import sha256

from qtrade_adapters.kraken import load_hourly
from qtrade_research.backtest import EQUITY_DAILY_FORMAT, EQUITY_FORMAT, EQUITY_SERIES_FORMAT
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import SessionLocal
from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import publish_snapshot, register_instrument


def backfill(sessions: sessionmaker[Session]) -> int:
    with sessions() as database:
        dataset_ids = database.scalars(
            select(DatasetRecord.id).where(DatasetRecord.payload.is_not(None))
        ).all()

    migrated = 0
    for dataset_id in dataset_ids:
        with sessions.begin() as database:
            record = database.get_one(DatasetRecord, dataset_id)
            raw = record.payload
            if raw is None:
                continue
            if sha256(raw).hexdigest() != record.sha256:
                raise ValueError(f"Source checksum mismatch for dataset {dataset_id}")
            if (
                record.source_format == EQUITY_FORMAT
                or record.source_format == EQUITY_SERIES_FORMAT
                or record.source_format == EQUITY_DAILY_FORMAT
            ):
                raise ValueError(f"Unexpected legacy equity payload for dataset {dataset_id}")
            dataset = load_hourly(raw, record.instrument, record.source_format)
            if (
                len(dataset.candles) != record.candle_count
                or dataset.candles[0].opened_at.isoformat() != record.first_opened_at
                or dataset.candles[-1].closed_at.isoformat() != record.last_closed_at
            ):
                raise ValueError(f"Normalized history disagrees with dataset {dataset_id}")
            snapshot = publish_snapshot(database, dataset_id, record.instrument, raw, dataset)
            register_instrument(database, record.instrument)
            database.add(snapshot)
            record.payload = None
        migrated += 1
    return migrated


def main() -> None:
    print(f"Migrated {backfill(SessionLocal)} research datasets")


if __name__ == "__main__":
    main()
