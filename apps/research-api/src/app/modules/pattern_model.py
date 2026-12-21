from typing import Literal

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PatternJob(Base):
    __tablename__ = "research_pattern_jobs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("research_datasets.id"))
    created_at: Mapped[str] = mapped_column(String(40))
    configuration: Mapped[str] = mapped_column(Text)
    status: Mapped[Literal["queued", "running", "cancelled", "failed", "completed"]] = (
        mapped_column(String(10))
    )
    report: Mapped[str | None] = mapped_column(Text, deferred=True)
