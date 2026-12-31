from typing import Literal

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.modules.job_state import JobState

ExperimentStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class ExperimentRecord(JobState, Base):
    __tablename__ = "research_experiments"
    __table_args__ = (Index("ix_research_experiments_queue", "status", "created_at", "id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("research_datasets.id"))
    status: Mapped[ExperimentStatus] = mapped_column(String(10))
    created_at: Mapped[str] = mapped_column(String(32))
    configuration: Mapped[str] = mapped_column(Text, deferred=True)
    completed_replays: Mapped[int]
    planned_replays: Mapped[int]
    report: Mapped[str | None] = mapped_column(Text, deferred=True)
    error_code: Mapped[str | None] = mapped_column(String(48))
