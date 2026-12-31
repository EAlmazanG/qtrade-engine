import re
from datetime import datetime

from pydantic import BaseModel
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    ResearchSourceFormat,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.datasets.model import PATTERN_FORMATS, DatasetRecord, FeeMarket, PatternFormat
from app.modules.datasets.storage import daily_asset_types


class DatasetView(BaseModel):
    id: str
    sha256: str
    instrument: str
    asset_type: str
    instrument_key: str
    fee_market: FeeMarket | None
    timeframe: str
    research_only: bool
    source_format: ResearchSourceFormat | PatternFormat
    candle_count: int
    first_opened_at: datetime
    last_closed_at: datetime


def describe(database: Session, rows: list[DatasetRecord]) -> list[DatasetView]:
    kinds = daily_asset_types(
        database,
        {
            r.instrument
            for r in rows
            if r.source_format.startswith("us-equity")
            or r.source_format in ("pattern-daily", "pattern-minute")
        },
    )
    result = []
    for row in rows:
        fmt = row.source_format
        daily = fmt in (EQUITY_DAILY_FORMAT, "pattern-daily", "pattern-spot-daily")
        minute = fmt in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, "pattern-minute")
        crypto = row.spot
        kind = (
            "crypto"
            if crypto
            else kinds.get(row.instrument, "index" if row.instrument.startswith("^") else "stock")
        )
        market = "spot" if crypto else "us"
        result.append(
            DatasetView(
                id=row.id,
                sha256=row.sha256,
                instrument=row.instrument,
                asset_type=kind,
                fee_market=None if kind == "index" else row.fee_market,
                instrument_key=f"{market}:{row.instrument}",
                timeframe="1d" if daily else "1m" if minute else "1h",
                research_only=fmt in PATTERN_FORMATS,
                source_format=fmt,
                candle_count=row.candle_count,
                first_opened_at=datetime.fromisoformat(row.first_opened_at),
                last_closed_at=datetime.fromisoformat(row.last_closed_at),
            )
        )
    return result


def resolve(database: Session, reference: str) -> DatasetRecord:
    if re.fullmatch("[a-f0-9]{64}", reference):
        row = database.get(DatasetRecord, reference)
        if row is None or row.archived:
            raise ValueError("Unknown or archived dataset")
        return row
    match = re.fullmatch(r"(us|spot):([A-Z0-9^][A-Z0-9./-]{0,15})@(1m|1h|1d)", reference)
    if not match:
        raise ValueError("Expected an active dataset ID or market:symbol@timeframe")
    rows = list(
        database.scalars(
            select(DatasetRecord)
            .where(DatasetRecord.instrument == match[2], DatasetRecord.archived.is_(False))
            .order_by(
                DatasetRecord.candle_count.desc(),
                DatasetRecord.last_closed_at.desc(),
                DatasetRecord.id,
            )
        )
    )
    for row, view in zip(rows, describe(database, rows), strict=True):
        if f"{view.instrument_key}@{view.timeframe}" == reference:
            return row
    raise ValueError("No matching active history")
