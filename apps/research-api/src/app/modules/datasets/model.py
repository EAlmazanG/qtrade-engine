from typing import Literal

from qtrade_research.backtest import ResearchSourceFormat
from sqlalchemy import ForeignKey, LargeBinary, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AssetRecord(Base):
    __tablename__ = "catalog_assets"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)


class InstrumentRecord(Base):
    __tablename__ = "catalog_instruments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    base_asset: Mapped[str] = mapped_column(ForeignKey(AssetRecord.code))
    quote_asset: Mapped[str] = mapped_column(ForeignKey(AssetRecord.code))
    kind: Mapped[str] = mapped_column(String(16))


class VenueInstrumentRecord(Base):
    __tablename__ = "catalog_venue_instruments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    instrument_id: Mapped[str] = mapped_column(ForeignKey(InstrumentRecord.id))
    venue: Mapped[str] = mapped_column(String(16))
    symbol: Mapped[str] = mapped_column(String(32))


class TradingRulesRecord(Base):
    __tablename__ = "catalog_trading_rules"

    venue_instrument_id: Mapped[str] = mapped_column(
        ForeignKey(VenueInstrumentRecord.id), primary_key=True
    )
    observed_at: Mapped[str] = mapped_column(String(40), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    tick_size: Mapped[str]
    lot_decimals: Mapped[int]
    min_quantity: Mapped[str]
    min_notional: Mapped[str]
    source_sha256: Mapped[str] = mapped_column(String(64))


PatternFormat = Literal["pattern-daily", "pattern-hourly"]
PATTERN_FORMATS = ("pattern-daily", "pattern-hourly")


class DatasetRecord(Base):
    __tablename__ = "research_datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64))
    instrument: Mapped[str] = mapped_column(String(16))
    source_format: Mapped[ResearchSourceFormat | PatternFormat] = mapped_column(String(24))
    archived: Mapped[bool] = mapped_column(server_default=false())
    candle_count: Mapped[int]
    first_opened_at: Mapped[str] = mapped_column(String(32))
    last_closed_at: Mapped[str] = mapped_column(String(32))
    payload: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)

    @property
    def replay_format(self) -> ResearchSourceFormat:
        if self.source_format == "pattern-daily" or self.source_format == "pattern-hourly":
            raise ValueError("Pattern histories cannot be replayed")
        return self.source_format


class SnapshotRecord(Base):
    __tablename__ = "research_dataset_snapshots"

    dataset_id: Mapped[str] = mapped_column(ForeignKey(DatasetRecord.id), primary_key=True)
    venue_instrument_id: Mapped[str] = mapped_column(ForeignKey(VenueInstrumentRecord.id))
    schema_version: Mapped[int]
    parquet_sha256: Mapped[str] = mapped_column(String(64))
    interval_minutes: Mapped[int]
    availability_policy: Mapped[str] = mapped_column(String(32))
    skipped_open_candles: Mapped[int]
