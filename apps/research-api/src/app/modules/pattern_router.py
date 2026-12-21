from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from qtrade_engine.pattern_context import (
    DAILY,
    HOURS,
    MINUTES,
    SESSION_EVENTS,
    STATES,
    validate_conditions,
)
from qtrade_engine.scanner import EVENTS
from qtrade_research.pattern_lab import canonical_combination
from qtrade_research.pattern_robustness import Plan
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.modules.datasets.model import DatasetRecord
from app.modules.pattern_model import PatternJob

router = APIRouter(prefix="/patterns", tags=["pattern laboratory"])
Database = Annotated[Session, Depends(get_session)]


class Robustness(BaseModel):
    model_config = ConfigDict(extra="forbid")
    horizons: tuple[Annotated[int, Field(strict=True)], ...] = Field(min_length=1, max_length=10)
    all_frames: bool = Field(default=False, strict=True)
    auto_pairs: bool = Field(default=False, strict=True)
    stop: int = Field(default=100, strict=True)
    target: int = Field(default=200, strict=True)
    additional: tuple[Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")], ...] = Field(
        default=(), max_length=3
    )

    def plan(self) -> Plan:
        return Plan(self.horizons, self.all_frames, self.auto_pairs, self.stop, self.target)


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parent_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    combination: tuple[str, ...] = ()
    dataset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    cost_bps: Decimal = Field(ge=0, lt=10000, decimal_places=4, max_digits=8)
    studies: int = Field(default=1, ge=1, le=1000000, strict=True)
    robustness: Robustness | None = None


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
    if body.parent_id:
        parent = db.get(PatternJob, body.parent_id)
        if not parent or parent.status != "completed":
            raise HTTPException(422, "Expected a completed parent study")
        if body.studies <= Submission.model_validate_json(parent.configuration).studies:
            raise HTTPException(422, "Include the parent in the search count")
    try:
        body.combination = canonical_combination(body.combination)
        validate_conditions(body.combination, dataset.source_format)
        if body.robustness:
            options = body.robustness
            sizes = [dataset.candle_count]
            symbols = {dataset.instrument}
            options.additional = tuple(sorted(options.additional))
            for key in options.additional:
                item = db.get(DatasetRecord, key)
                if (
                    not item
                    or item.archived
                    or item.source_format != dataset.source_format
                    or item.instrument in symbols
                ):
                    raise ValueError("Choose distinct assets with the same history format")
                symbols.add(item.instrument)
                sizes.append(item.candle_count)
            options.plan().validate(dataset.source_format, body.combination, sizes)
    except ValueError as exc:
        raise HTTPException(422, detail={"message": str(exc)}) from exc
    body.cost_bps = Decimal(format(body.cost_bps.normalize(), "f")) if body.cost_bps else Decimal(0)
    config = body.model_dump_json(exclude={"robustness"} if not body.robustness else set())
    version = (
        "v4" if body.robustness else "v3" if any("@" in key for key in body.combination) else "v2"
    )
    key = sha256((f"pattern-study-{version}:" + config).encode()).hexdigest()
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
def recent(db: Database, offset: Annotated[int, Query(ge=0)] = 0) -> list[dict[str, str]]:
    return [
        view(job)
        for job in db.scalars(
            select(PatternJob)
            .order_by(PatternJob.created_at.desc(), PatternJob.id)
            .offset(offset)
            .limit(50)
        )
    ]


@router.get("/catalog")
def catalog() -> dict[str, object]:
    return {
        "events": EVENTS,
        "version": 3,
        "states": STATES,
        "frames": {"minute": MINUTES, "hourly": HOURS, "daily": DAILY},
        "native_only": sorted(SESSION_EVENTS),
        "condition_format": "event@frame:window:lag",
        "horizons": [1, 5, 10, 20],
        "matching": "latest_closed_at_shortest_close",
        "max_components": 4,
    }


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
