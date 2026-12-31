import json
from dataclasses import asdict, dataclass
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
    SPOT_DAILY,
    STATES,
    Condition,
    validate_conditions,
)
from qtrade_engine.scanner import EVENTS
from qtrade_research.pattern_archive import SESSION_ARCHIVES
from qtrade_research.pattern_capacity import capacity
from qtrade_research.pattern_lab import DEFAULT_HORIZONS, canonical_combination
from qtrade_research.pattern_links import Link
from qtrade_research.pattern_robustness import DEFAULT_SCAN, Plan
from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import get_session, lock_catalog
from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.series_catalog import describe
from app.modules.fee_profiles import Origins, StudyFee, record_origins
from app.modules.jobs import retry
from app.modules.pattern_model import PatternJob
from app.modules.pattern_plans import ResearchPlan, list_plans

router = APIRouter(prefix="/patterns", tags=["pattern laboratory"])
Database = Annotated[Session, Depends(get_session)]


class Robustness(BaseModel):
    model_config = ConfigDict(extra="forbid")
    horizons: tuple[Annotated[int, Field(strict=True)], ...] = Field(min_length=1, max_length=10)
    all_frames: bool = Field(default=False, strict=True)
    auto_pairs: bool = Field(default=False, strict=True)
    stop: int = Field(default=DEFAULT_SCAN.stop, strict=True)
    target: int = Field(default=DEFAULT_SCAN.target, strict=True)
    additional: tuple[Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")], ...] = Field(
        default=(), max_length=3
    )

    def plan(self) -> Plan:
        return Plan(self.horizons, self.all_frames, self.auto_pairs, self.stop, self.target)


class ExternalCondition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    condition: str = Field(max_length=100)
    max_age_minutes: int = Field(default=0, strict=True, ge=0, le=10080)


StudyRate = Annotated[Decimal, Field(ge=0, lt=10000, decimal_places=4, max_digits=8)]


class Submission(BaseModel):
    contexts: tuple[ExternalCondition, ...] = Field(default=(), max_length=3)
    model_config = ConfigDict(extra="forbid")
    parent_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    combination: tuple[str, ...] = ()
    dataset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    fee_profile: StudyFee | None = Field(default=None, exclude=True)
    rate_reference: StudyFee | None = Field(default=None, exclude=True)
    cost_bps: StudyRate | None = None
    additional_costs: dict[str, StudyRate | StudyFee] | None = Field(default=None, max_length=3)
    studies: int = Field(default=1, ge=1, le=1000000, strict=True)
    robustness: Robustness | None = None
    research_plan: ResearchPlan | None = None


def validate_links(body: Submission, dataset: DatasetRecord, db: Session) -> list[int]:
    if not body.robustness or body.robustness.additional:
        raise ValueError("Use a single target with robustness checks")
    if not body.combination or len(body.combination) + len(body.contexts) > 4:
        raise ValueError("Choose one target event and up to four total conditions")
    body.combination = tuple(sorted(Condition.parse(key).key for key in body.combination))
    target = describe(db, [dataset])[0]
    if target.timeframe != "1m" and any(
        Condition.parse(key).event in SESSION_EVENTS for key in body.combination
    ):
        raise ValueError("This event requires minute sessions")
    seen = {(target.instrument_key, target.timeframe)}
    sizes = []
    for rule in body.contexts:
        row = db.get(DatasetRecord, rule.dataset_id)
        if row is None or row.archived:
            raise ValueError("Unknown context history")
        view = describe(db, [row])[0]
        series = (view.instrument_key, view.timeframe)
        if series in seen:
            raise ValueError("Choose distinct context series")
        seen.add(series)
        if (
            view.first_opened_at >= target.last_closed_at
            or view.last_closed_at <= target.first_opened_at
        ):
            raise ValueError("Histories must overlap")
        (condition,) = validate_conditions(
            (rule.condition,), row.source_format, require_trigger=False
        )
        if condition.event in SESSION_EVENTS and view.timeframe != "1m":
            raise ValueError("This event requires minute sessions")
        rule.condition = condition.key
        sizes.append(row.candle_count)
    body.contexts = tuple(sorted(body.contexts, key=lambda x: x.dataset_id))
    return sizes


def view(job: PatternJob) -> dict[str, object]:
    return {
        "id": job.id,
        "status": job.status,
        "progress": job.progress,
        "error_code": job.error_code,
        "dataset_id": job.dataset_id,
        "created_at": job.created_at,
        "configuration": job.configuration,
        "retries": job.retries,
    }


def validate_study(body: Submission, db: Session) -> DatasetRecord:
    dataset = db.get(DatasetRecord, body.dataset_id)
    if not dataset or dataset.archived:
        raise HTTPException(404, "Unknown history")
    plan = body.research_plan
    if plan:
        plan.check(db)
        if "studies" in body.model_fields_set and body.studies != plan.budget:
            raise HTTPException(422, detail={"message": "Use the registered research budget."})
        body.studies = plan.budget
    if body.parent_id:
        parent = db.get(PatternJob, body.parent_id)
        if not parent or parent.status != "completed":
            raise HTTPException(422, "Expected a completed parent study")
        earlier = Submission.model_validate_json(parent.configuration)
        if earlier.research_plan and not earlier.research_plan.preregistration:
            if earlier.research_plan != plan:
                raise HTTPException(422, detail={"message": "Keep the parent research plan."})
        elif (plan and plan.external < earlier.studies) or (
            not plan and body.studies <= earlier.studies
        ):
            raise HTTPException(422, "Include the parent in the search count")
    try:
        context_sizes = validate_links(body, dataset, db) if body.contexts else []
        if not body.contexts:
            body.combination = canonical_combination(body.combination)
        validate_conditions(body.combination, dataset.source_format)
        if body.robustness:
            options = body.robustness
            sizes = [dataset.candle_count, *context_sizes]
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
    return dataset


@router.post("/capacity")
def preview(body: Submission, db: Database) -> dict[str, object]:
    dataset = validate_study(body, db)
    sizes = {dataset.instrument: dataset.candle_count}
    if body.robustness:
        for key in body.robustness.additional:
            row = db.get_one(DatasetRecord, key)
            sizes[row.instrument] = row.candle_count
    links = []
    counts = []
    for rule in body.contexts:
        row = db.get_one(DatasetRecord, rule.dataset_id)
        view = describe(db, [row])[0]
        counts.append(row.candle_count)
        links.append(
            Link(
                row.instrument,
                view.timeframe,
                row.source_format,
                rule.condition,
                rule.max_age_minutes,
            )
        )
    return capacity(
        dataset.source_format,
        sizes,
        body.combination,
        body.studies,
        body.robustness.plan() if body.robustness else None,
        links,
        counts,
    )


def resolve_costs(body: Submission, db: Session, dataset: DatasetRecord) -> Origins:
    snapshots: Origins = {}

    def rate(value: Decimal | StudyFee | None, target: DatasetRecord) -> Decimal:
        if value is None:
            raise ValueError("Missing study cost")
        amount = value.estimate(db, target, snapshots) if isinstance(value, StudyFee) else value
        return Decimal(format(amount.normalize(), "f")) if amount else Decimal(0)

    if (body.fee_profile is None) == (body.cost_bps is None):
        raise ValueError("Provide either fee_profile or cost_bps")
    extra = body.robustness.additional if body.robustness else ()
    costs = body.additional_costs
    if costs is not None:
        if not extra or set(costs) != set(extra):
            raise ValueError("Provide one cost for each additional dataset")
        body.additional_costs = {
            key: rate(costs[key], db.get_one(DatasetRecord, key)) for key in extra
        }
    elif extra and body.fee_profile:
        if body.fee_profile.quantity is not None:
            raise ValueError("Use separate reference orders or an explicit common cost_bps")
        for key in extra:
            rate(body.fee_profile, db.get_one(DatasetRecord, key))
    body.cost_bps = rate(body.fee_profile or body.cost_bps, dataset)
    if body.rate_reference:
        if not extra or costs is not None or body.fee_profile is not None:
            raise ValueError("A common rate reference requires one shared explicit rate")
        if rate(body.rate_reference, dataset) != body.cost_bps:
            raise ValueError("Reference profile does not match the shared rate")
        snapshots[dataset.id]["shared_with"] = list(extra)
    return snapshots


@dataclass(frozen=True)
class PreparedStudy:
    key: str
    config: str
    snapshots: Origins
    body: Submission


def prepare(body: Submission, db: Session) -> PreparedStudy:
    if body.research_plan and body.research_plan.preregistration:
        raise HTTPException(422, "Preregistration IDs are assigned by the service")
    dataset = validate_study(body, db)
    try:
        snapshots = resolve_costs(body, db, dataset)
    except ValueError as exc:
        raise HTTPException(422, detail={"message": str(exc)}) from exc
    excluded = set()
    if body.additional_costs is None:
        excluded.add("additional_costs")
    if body.research_plan is None:
        excluded.add("research_plan")
    if not body.contexts:
        excluded.add("contexts")
    if not body.robustness:
        excluded.add("robustness")
    config = body.model_dump_json(exclude=excluded)
    version = (
        "v5"
        if body.contexts
        else "v4"
        if body.robustness
        else "v3"
        if any("@" in key for key in body.combination)
        else "v2"
    )
    identity = (
        body.model_dump_json(exclude=excluded | {"parent_id"}) if body.research_plan else config
    )
    needs_calendar = dataset.source_format in SESSION_ARCHIVES or any(
        db.get_one(DatasetRecord, rule.dataset_id).source_format in SESSION_ARCHIVES
        for rule in body.contexts
    )
    evidence = 4 if needs_calendar else 3 if body.robustness else 2
    key = sha256((f"pattern-study-{version}:evidence-{evidence}:" + identity).encode()).hexdigest()
    return PreparedStudy(key, config, snapshots, body)


def enqueue(study: PreparedStudy, db: Session, digest: str | None = None) -> str:
    body, config, key = study.body, study.config, study.key
    if digest and body.research_plan:
        body.research_plan.preregistration = digest
        normalized = json.loads(config)
        normalized["research_plan"] = body.research_plan.model_dump()
        config = json.dumps(normalized, separators=(",", ":"), ensure_ascii=False)
        key = sha256(f"preregistered-v1:{digest}:{key}".encode()).hexdigest()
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
    if body.research_plan:
        body.research_plan.register(db, key)
    record_origins(db, "patterns", key, study.snapshots)
    return key


@router.post("/preregister")
def preregister(
    variants: Annotated[list[Submission], Field(min_length=1, max_length=32)], db: Database
) -> list[dict[str, object]]:
    plan = variants[0].research_plan
    if (
        not plan
        or plan.budget != plan.external + len(variants)
        or any(
            item.research_plan != plan or item.parent_id != variants[0].parent_id
            for item in variants
        )
    ):
        raise HTTPException(422, "Use one plan and parent and allocate every local attempt")
    lock_catalog(db)
    studies = [prepare(item, db) for item in variants]
    keys = sorted({item.key for item in studies})
    if len(keys) != len(studies):
        raise HTTPException(422, "Duplicate planned variant")
    digest = sha256(("pattern-family-v1:" + "".join(keys)).encode()).hexdigest()
    ids = [enqueue(item, db, digest) for item in studies]
    db.commit()
    return [view(db.get_one(PatternJob, key)) for key in ids]


@router.post("")
def submit(body: Submission, db: Database) -> dict[str, object]:
    lock_catalog(db)
    key = enqueue(prepare(body, db), db)
    retry(db, db.get_one(PatternJob, key))
    db.commit()
    return view(db.get_one(PatternJob, key))


@router.get("")
def recent(
    db: Database,
    offset: Annotated[int, Query(ge=0)] = 0,
    before: str | None = None,
    after: str | None = None,
    watch: Annotated[list[str] | None, Query(max_length=50)] = None,
) -> list[dict[str, object]]:
    if sum((bool(offset), before is not None, after is not None, watch is not None)) > 1:
        raise HTTPException(422, "Choose one study history filter")
    query = select(PatternJob)
    created, key = PatternJob.created_at, PatternJob.id
    if watch is not None:
        query = query.where(key.in_(watch))
    if before is not None or after is not None:
        anchor = db.get(PatternJob, before if before is not None else after)
        if anchor is None:
            raise HTTPException(404, "Unknown study cursor")
        tied = created == anchor.created_at
        if after is not None:
            query = query.where((created > anchor.created_at) | (tied & (key < anchor.id)))
            newer = db.scalars(query.order_by(created, key.desc()).limit(50))
            return [view(job) for job in newer][::-1]
        query = query.where((created < anchor.created_at) | (tied & (key > anchor.id)))
    page = query.order_by(created.desc(), key).offset(offset).limit(50)
    return [view(job) for job in db.scalars(page)]


@router.get("/plans")
def plans(db: Database) -> list[dict[str, object]]:
    return list_plans(db)


@router.get("/catalog")
def catalog() -> dict[str, object]:
    return {
        "events": EVENTS,
        "version": 3,
        "states": STATES,
        "frames": {"minute": MINUTES, "hourly": HOURS, "daily": DAILY, "spot_daily": SPOT_DAILY},
        "native_only": sorted(SESSION_EVENTS),
        "condition_format": "event@frame:window:lag",
        "horizons": DEFAULT_HORIZONS,
        "robust_defaults": {**asdict(DEFAULT_SCAN), "additional": []},
        "matching": "latest_closed_at_shortest_close",
        "max_components": 4,
        "contexts": {
            "max_age_minutes": [0, 10080],
            "max_series": 3,
            "requires_robustness": True,
            "alignment": "latest_closed_once",
        },
    }


@router.get("/{key}")
def get_job(key: str, db: Database) -> dict[str, object]:
    job = db.get(PatternJob, key)
    if job is None:
        raise HTTPException(404, "Unknown study")
    return view(job)


@router.post("/{key}/retry")
def retry_study(key: str, db: Database) -> dict[str, object]:
    job = db.get(PatternJob, key)
    if job is None:
        raise HTTPException(404, "Unknown study")
    if job.status in ("failed", "cancelled"):
        validate_study(Submission.model_validate_json(job.configuration), db)
        retry(db, job)
    db.commit()
    return get_job(key, db)


@router.post("/{key}/cancel")
def cancel(key: str, db: Database) -> dict[str, object]:
    db.execute(
        update(PatternJob)
        .where(PatternJob.id == key, PatternJob.status.in_(("running", "queued")))
        .values(status="cancelled")
    )
    db.commit()
    return get_job(key, db)


def _summary(raw: str) -> str:
    report = json.loads(raw)
    for i, asset in enumerate(report.get("assets", [])):
        for j, panel in enumerate(asset["reports"]):
            for k, row in enumerate(panel["rows"]):
                panel["rows"][k] = {
                    "detail": f"{i}.{j}.{k}",
                    **{
                        field: row[field]
                        for field in (
                            "pattern",
                            "horizon",
                            "side",
                            "grade",
                            "review_ready",
                            "grouped_adjusted",
                        )
                        if field in row
                    },
                    "validation": [
                        {field: effect[field] for field in ("net", "pairs", "excess")}
                        for effect in row["validation"]
                    ],
                }
    return json.dumps(report, separators=(",", ":"))


@router.get("/{key}/report")
def report(
    key: str,
    db: Database,
    summary: bool = False,
    finding: Annotated[str | None, Query(pattern=r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$")] = None,
) -> Response:
    if finding is not None:
        if summary:
            raise HTTPException(422, "Choose either the study summary or a finding")
        asset, panel, row = finding.split(".")
        path = f"$.assets[{asset}].reports[{panel}].rows[{row}]"
        raw = db.scalar(
            select(func.json_extract(PatternJob.report, path)).where(PatternJob.id == key)
        )
    else:
        raw = db.scalar(select(PatternJob.report).where(PatternJob.id == key))
    if not raw:
        raise HTTPException(404, "Report unavailable")
    return Response(_summary(raw) if summary else raw, media_type="application/json")
