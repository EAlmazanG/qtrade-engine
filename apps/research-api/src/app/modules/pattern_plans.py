from unicodedata import normalize

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.modules.pattern_model import PatternJob, ResearchPlanRecord, StudyAttempt


class ResearchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=160)
    budget: int = Field(strict=True, ge=1, le=1000000)
    external: int = Field(default=0, strict=True, ge=0, lt=1000000)

    preregistration: str | None = Field(
        default=None, pattern=r"^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        key = " ".join(normalize("NFKC", value).casefold().split())
        if not key or len(key) > 160 or not key.isprintable():
            raise ValueError("Invalid research question")
        return key

    def check(self, db: Session) -> None:
        if self.external >= self.budget:
            raise HTTPException(422, detail={"message": "Reserve at least one local attempt."})
        saved = db.get(ResearchPlanRecord, self.question)
        if saved and (saved.budget, saved.external) != (self.budget, self.external):
            raise HTTPException(
                409, detail={"message": "This question already has a fixed budget."}
            )

    def register(self, db: Session, key: str) -> None:
        # The preceding job insert holds SQLite's write lock until both records commit.
        db.execute(
            insert(ResearchPlanRecord)
            .values(**self.model_dump(exclude={"preregistration"}))
            .on_conflict_do_nothing()
        )
        self.check(db)
        db.execute(
            insert(StudyAttempt).values(question=self.question, job_id=key).on_conflict_do_nothing()
        )
        count = db.scalar(
            select(func.count())
            .select_from(StudyAttempt)
            .where(StudyAttempt.question == self.question)
        )
        if count is not None and count + self.external > self.budget:
            raise HTTPException(
                409,
                detail={
                    "message": "Research budget exhausted. Only identical retries are allowed."
                },
            )


def list_plans(db: Session) -> list[dict[str, object]]:
    rows = db.execute(
        select(
            ResearchPlanRecord,
            func.count(StudyAttempt.job_id),
            func.max(
                func.json_extract(PatternJob.configuration, "$.research_plan.preregistration")
            ),
        )
        .join(StudyAttempt, StudyAttempt.question == ResearchPlanRecord.question)
        .join(PatternJob, PatternJob.id == StudyAttempt.job_id)
        .group_by(ResearchPlanRecord.question)
        .order_by(ResearchPlanRecord.question)
    )
    return [
        dict(
            question=plan.question,
            budget=plan.budget,
            external=plan.external,
            local=count,
            remaining=plan.budget - plan.external - count,
            **({"preregistration": digest} if digest else {}),
        )
        for plan, count, digest in rows
    ]
