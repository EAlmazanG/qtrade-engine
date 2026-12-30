from datetime import UTC, datetime
from secrets import randbits

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.modules.datasets.model import DatasetRecord
from app.modules.experiments.model import ExperimentRecord
from app.modules.pattern_model import PatternJob
from app.modules.runs.model import RunRecord

Job = RunRecord | ExperimentRecord | PatternJob


def claim(sessions: sessionmaker[Session], model: type[Job]) -> tuple[str, int] | None:
    queued = (
        select(model.id)
        .where(model.status == "queued")
        .order_by(model.created_at, model.id)
        .limit(1)
        .scalar_subquery()
    )
    # Recreated content-addressed jobs must reject claims from before deletion.
    with sessions.begin() as database:
        row = database.execute(
            update(model)
            .where(model.id == queued)
            .values(status="running", generation=randbits(62))
            .returning(model.id, model.generation)
        ).first()
        return (row[0], row[1]) if row else None


def retry(database: Session, job: Job) -> None:
    if job.status not in ("failed", "cancelled"):
        return
    if database.get_one(DatasetRecord, job.dataset_id).archived:
        raise HTTPException(409, detail={"message": "Restore the history before retrying."})
    model = type(job)
    previous: dict[str, object] = {
        "status": job.status,
        "retried_at": datetime.now(UTC).isoformat(),
    }
    reset: dict[str, object] = {"status": "queued"}
    previous["error_code"] = job.error_code
    reset["error_code"] = None
    if isinstance(job, PatternJob):
        previous["progress"] = job.progress
        reset["progress"] = None
    if isinstance(job, ExperimentRecord):
        previous["completed_replays"] = job.completed_replays
        reset["completed_replays"] = 0
    database.execute(
        update(model)
        .where(model.id == job.id, model.status == job.status, model.generation == job.generation)
        .values(**reset, retries=[*job.retries, previous], generation=job.generation + 1)
    )
