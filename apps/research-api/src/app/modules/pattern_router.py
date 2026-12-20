from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.modules.datasets.model import DatasetRecord
from app.modules.pattern_model import PatternJob

router = APIRouter(prefix="/patterns", tags=["pattern laboratory"])
Database = Annotated[Session, Depends(get_session)]


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    cost_bps: Decimal = Field(ge=0, lt=10000, decimal_places=4, max_digits=8)
    studies: int = Field(default=1, ge=1, le=1000000, strict=True)


def view(job: PatternJob) -> dict[str, str]:
    return {
        "id": job.id,
        "status": job.status,
        "dataset_id": job.dataset_id,
        "created_at": job.created_at,
        "configuration": job.configuration,
    }


@router.post("")
def submit(body: Submission, db: Database) -> dict[str, str]:
    dataset = db.get(DatasetRecord, body.dataset_id)
    if not dataset or dataset.archived:
        raise HTTPException(404, "Unknown history")
    config = body.model_dump_json()
    key = sha256(("pattern-study-embargo-v1:" + config).encode()).hexdigest()
    db.execute(
        insert(PatternJob)
        .values(
            id=key,
            dataset_id=body.dataset_id,
            status="queued",
            configuration=config,
            created_at=datetime.now(UTC).isoformat(),
        )
        .on_conflict_do_nothing()
    )
    db.execute(
        update(PatternJob)
        .where(PatternJob.id == key, PatternJob.status.in_(("cancelled", "failed")))
        .values(status="queued")
    )
    db.commit()
    return view(db.get_one(PatternJob, key))


@router.get("")
def recent(db: Database) -> list[dict[str, str]]:
    return [
        view(job)
        for job in db.scalars(select(PatternJob).order_by(PatternJob.created_at.desc()).limit(50))
    ]


@router.get("/{key}")
def get_job(key: str, db: Database) -> dict[str, str]:
    job = db.get(PatternJob, key)
    if job is None:
        raise HTTPException(404, "Unknown study")
    return view(job)


@router.post("/{key}/cancel")
def cancel(key: str, db: Database) -> dict[str, str]:
    db.execute(
        update(PatternJob)
        .where(PatternJob.id == key, PatternJob.status.in_(("running", "queued")))
        .values(status="cancelled")
    )
    db.commit()
    return get_job(key, db)


@router.get("/{key}/report")
def report(key: str, db: Database) -> Response:
    job = db.get(PatternJob, key)
    if not job or not job.report:
        raise HTTPException(404, "Report unavailable")
    return Response(job.report, media_type="application/json")
