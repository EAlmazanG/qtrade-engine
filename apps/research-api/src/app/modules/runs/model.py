from typing import Literal

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.modules.job_state import JobState

RunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class RunRecord(JobState, Base):
    __tablename__ = "research_runs"
    __table_args__ = (Index("ix_research_runs_queue", "status", "created_at", "id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("research_datasets.id"))
    status: Mapped[RunStatus] = mapped_column(String(10))
    created_at: Mapped[str] = mapped_column(String(32))
    parameters: Mapped[str] = mapped_column(Text, deferred=True)
    manifest: Mapped[str] = mapped_column(Text, deferred=True)
    report: Mapped[str | None] = mapped_column(Text, deferred=True)
    error_code: Mapped[str | None] = mapped_column(String(32))


class RunSummaryRecord(Base):
    __tablename__ = "research_run_summaries"

    run_id: Mapped[str] = mapped_column(ForeignKey(RunRecord.id), primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
