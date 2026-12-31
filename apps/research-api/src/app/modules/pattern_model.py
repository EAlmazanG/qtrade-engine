from typing import Literal

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.modules.job_state import JobState


class PatternJob(JobState, Base):
    __tablename__ = "research_pattern_jobs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("research_datasets.id"))
    created_at: Mapped[str] = mapped_column(String(40))
    configuration: Mapped[str] = mapped_column(Text)
    status: Mapped[Literal["queued", "running", "cancelled", "failed", "completed"]] = (
        mapped_column(String(10))
    )
    error_code: Mapped[str | None] = mapped_column(String(32))
    progress: Mapped[dict[str, int | str] | None] = mapped_column(JSON)
    report: Mapped[str | None] = mapped_column(Text, deferred=True)


class ResearchPlanRecord(Base):
    __tablename__ = "research_pattern_plans"
    question: Mapped[str] = mapped_column(String(160), primary_key=True)
    budget: Mapped[int]
    external: Mapped[int]


class StudyAttempt(Base):
    __tablename__ = "research_pattern_attempts"
    job_id: Mapped[str] = mapped_column(ForeignKey("research_pattern_jobs.id"), primary_key=True)
    question: Mapped[str] = mapped_column(ForeignKey("research_pattern_plans.question"), index=True)
