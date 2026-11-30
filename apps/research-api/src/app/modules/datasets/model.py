from qtrade_adapters.kraken import SourceFormat
from sqlalchemy import LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DatasetRecord(Base):
    __tablename__ = "research_datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64))
    instrument: Mapped[str] = mapped_column(String(16))
    source_format: Mapped[SourceFormat] = mapped_column(String(24))
    candle_count: Mapped[int]
    first_opened_at: Mapped[str] = mapped_column(String(32))
    last_closed_at: Mapped[str] = mapped_column(String(32))
    payload: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
