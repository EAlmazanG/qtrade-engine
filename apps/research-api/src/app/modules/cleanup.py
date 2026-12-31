"""Explicit, non-cascading cleanup of local research results."""

import json
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.session import get_session, lock_catalog
from app.modules.datasets.model import DatasetRecord, SnapshotRecord
from app.modules.datasets.storage import discard_files
from app.modules.experiments.model import ExperimentRecord
from app.modules.fee_profiles import FeeOrigin
from app.modules.pattern_model import PatternJob, StudyAttempt
from app.modules.runs.model import RunRecord, RunSummaryRecord

router = APIRouter(prefix="/storage")
Database = Annotated[Session, Depends(get_session)]
Kind = Literal["runs", "experiments", "patterns", "datasets"]
Key = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revisions: dict[Key, Key] = Field(min_length=1, max_length=200)
    confirm: Literal["delete"]


class Entry(BaseModel):
    id: str
    instrument: str
    status: str
    date: str
    description: str
    blocked: str | None
    revision: str


def entry(
    key: str,
    symbol: str,
    status: str,
    date: str,
    description: str,
    blocked: str | None,
    generation: int = 0,
) -> Entry:
    version = sha256(f"{key}:{status}:{date}:{generation}".encode()).hexdigest()
    return Entry(
        id=key,
        instrument=symbol,
        status=status,
        date=date,
        description=description,
        blocked=blocked,
        revision=version,
    )


def dependencies(db: Session) -> tuple[set[str], set[str]]:
    used = set(db.scalars(select(RunRecord.dataset_id)))
    used.update(db.scalars(select(ExperimentRecord.dataset_id)))
    parents = set()
    for primary, raw in db.execute(select(PatternJob.dataset_id, PatternJob.configuration)):
        config = json.loads(raw)
        used.add(primary)
        used.update((config.get("robustness") or {}).get("additional", []))
        used.update(x["dataset_id"] for x in config.get("contexts", []))
        if config.get("parent_id"):
            parents.add(config["parent_id"])
    return used, parents


@router.get("/{kind}")
def inventory(kind: Kind, db: Database) -> list[Entry]:
    used, parents = dependencies(db) if kind in ("patterns", "datasets") else (set(), set())
    if kind == "datasets":
        rows = db.scalars(
            select(DatasetRecord).order_by(
                DatasetRecord.instrument, DatasetRecord.last_closed_at.desc(), DatasetRecord.id
            )
        )
        return [
            entry(
                row.id,
                row.instrument,
                "Archived" if row.archived else "Active",
                row.last_closed_at,
                (
                    f"{row.source_format} · {row.first_opened_at[:10]} → "
                    f"{row.last_closed_at[:10]} · {row.candle_count}"
                ),
                "Used by research" if row.id in used else None,
            )
            for row in rows
        ]
    registered = set(db.scalars(select(StudyAttempt.job_id))) if kind == "patterns" else set()
    model: type[RunRecord] | type[ExperimentRecord] | type[PatternJob]
    model = (
        RunRecord if kind == "runs" else ExperimentRecord if kind == "experiments" else PatternJob
    )
    jobs = db.execute(
        select(model, DatasetRecord.instrument)
        .join(DatasetRecord, model.dataset_id == DatasetRecord.id)
        .order_by(model.created_at.desc(), model.id)
    )
    result = []
    for job, symbol in jobs:
        reason = None
        if job.status in ("running", "queued"):
            reason = "Cancel first"
        elif job.id in registered:
            reason = "Registered attempt"
        elif job.id in parents:
            reason = "Parent study"
        result.append(
            entry(
                job.id,
                symbol,
                job.status,
                job.created_at,
                job.dataset_id[:10],
                reason,
                job.generation,
            )
        )
    return result


@router.post("/{kind}/delete")
def remove(kind: Kind, body: Selection, db: Database) -> dict[str, int]:
    lock_catalog(db)
    selected = body.revisions
    allowed = {row.id: row.revision for row in inventory(kind, db) if not row.blocked}
    if any(allowed.get(key) != revision for key, revision in selected.items()):
        raise HTTPException(409, "Selection changed or protected")
    keys = list(selected)
    if kind == "datasets":
        db.execute(delete(SnapshotRecord).where(SnapshotRecord.dataset_id.in_(keys)))
        db.execute(delete(DatasetRecord).where(DatasetRecord.id.in_(keys)))
    else:
        db.execute(delete(FeeOrigin).where(FeeOrigin.kind == kind, FeeOrigin.job_id.in_(keys)))
        if kind == "runs":
            db.execute(delete(RunSummaryRecord).where(RunSummaryRecord.run_id.in_(keys)))
            db.execute(delete(RunRecord).where(RunRecord.id.in_(keys)))
        elif kind == "experiments":
            db.execute(delete(ExperimentRecord).where(ExperimentRecord.id.in_(keys)))
        else:
            db.execute(delete(PatternJob).where(PatternJob.id.in_(keys)))
    db.commit()
    pending = 0
    if kind == "datasets":
        # A concurrent reimport may have republished the same immutable identity.
        lock_catalog(db)
        for key in keys:
            if db.get(DatasetRecord, key) is None:
                try:
                    discard_files(db, key)
                except OSError:
                    pending += 1
        db.commit()
    return {"deleted": len(keys), "pending_files": pending}
