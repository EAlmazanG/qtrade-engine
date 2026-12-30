import re
from typing import Literal

from qtrade_research.backtest import ResearchSourceFormat
from qtrade_research.pattern_archive import PATTERN_FORMATS as PATTERN_FORMATS
from qtrade_research.pattern_archive import PatternFormat as PatternFormat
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


FeeMarket = Literal["us", "spot-EUR", "spot-USD"]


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
    def spot(self) -> bool:
        return self.source_format in (
            "pattern-spot-daily",
            "pattern-hourly",
            "kraken-ohlcvt",
            "kraken-ohlc-rest",
        )

    @property
    def fee_market(self) -> FeeMarket | None:
        if not self.spot:
            return "us" if "/" not in self.instrument else None
        if not re.fullmatch(r"[A-Z0-9]+/(USD|EUR)", self.instrument):
            return None
        return "spot-USD" if self.instrument.endswith("/USD") else "spot-EUR"

    @property
    def replay_format(self) -> ResearchSourceFormat:
        if (
            self.source_format == "pattern-daily"
            or self.source_format == "pattern-hourly"
            or self.source_format == "pattern-minute"
            or self.source_format == "pattern-spot-daily"
        ):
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
