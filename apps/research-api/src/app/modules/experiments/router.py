import json
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import DecimalException
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    encode_json,
)
from qtrade_research.experiment import check_budget, digest, identify
from qtrade_research.experiment_spec import parse_experiment
from qtrade_research.fold_uncertainty import diagnose_folds
from qtrade_research.holdout import proposal_parameters
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import get_session, lock_catalog
from app.modules.datasets.model import DatasetRecord
from app.modules.experiments.model import ExperimentRecord, ExperimentStatus
from app.modules.fee_profiles import FeeChoice, Origins, record_origins
from app.modules.jobs import retry
from app.modules.runs.router import RunSubmission, RunView, submit_run

router = APIRouter(prefix="/experiments", tags=["research experiments"])
Database = Annotated[Session, Depends(get_session)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ExperimentSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fee_profile: FeeChoice | None = None
    dataset_id: Identifier
    configuration: dict[str, object]


class ExperimentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    status: ExperimentStatus
    created_at: datetime
    completed_replays: int
    planned_replays: int
    error_code: str | None
    retries: list[dict[str, object]]


class ExperimentPage(BaseModel):
    items: list[ExperimentView]
    next_cursor: str | None


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status, detail={"code": code, "message": message, "request_id": uuid4().hex}
    )


def _get(experiment_id: str, database: Session) -> ExperimentRecord:
    record = database.get(ExperimentRecord, experiment_id)
    if record is None:
        raise _error(404, "experiment_not_found", "Experiment not found")
    return record


@router.post("", status_code=202, responses={200: {"model": ExperimentView}})
def submit_experiment(
    submission: ExperimentSubmission,
    request: Request,
    response: Response,
    database: Database,
) -> ExperimentView:
    lock_catalog(database)
    dataset = database.get(DatasetRecord, submission.dataset_id)
    if dataset is None or dataset.archived:
        raise _error(404, "dataset_not_found", "Dataset not found")
    snapshots: Origins = {}
    try:
        if submission.fee_profile:
            submission.fee_profile.apply(
                database, dataset, submission.configuration.get("parameters"), snapshots
            )
        spec = parse_experiment(submission.configuration)
        if dataset.replay_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT):
            quantity = spec.parameters.order_quantity
            if quantity != quantity.to_integral_value():
                raise ValueError("Equity experiments require a whole-share order quantity")
        _, planned, _ = check_budget(dataset.candle_count, spec)
        identity = identify(dataset.sha256, dataset.instrument, dataset.replay_format, spec)
    except (ValueError, DecimalException) as error:
        raise _error(422, "invalid_experiment", str(error)) from error
    experiment_id = digest(asdict(identity))
    database.execute(
        insert(ExperimentRecord)
        .values(
            id=experiment_id,
            dataset_id=dataset.id,
            status="queued",
            created_at=datetime.now(UTC).isoformat(),
            configuration=encode_json(submission.configuration),
            completed_replays=0,
            planned_replays=planned,
        )
        .on_conflict_do_nothing(index_elements=[ExperimentRecord.id])
    )
    record_origins(database, "experiments", experiment_id, snapshots)
    database.commit()
    record = _get(experiment_id, database)
    response.headers["Location"] = request.url_for("get_experiment", experiment_id=record.id).path
    response.status_code = 202 if record.status in ("queued", "running") else 200
    return ExperimentView.model_validate(record)


@router.get("")
def list_experiments(
    database: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    after: Identifier | None = None,
) -> ExperimentPage:
    statement = select(ExperimentRecord).order_by(ExperimentRecord.id).limit(limit + 1)
    if after is not None:
        statement = statement.where(ExperimentRecord.id > after)
    records = database.scalars(statement).all()
    return ExperimentPage(
        items=[ExperimentView.model_validate(record) for record in records[:limit]],
        next_cursor=records[limit - 1].id if len(records) > limit else None,
    )


@router.get("/{experiment_id}")
def get_experiment(experiment_id: Identifier, database: Database) -> ExperimentView:
    return ExperimentView.model_validate(_get(experiment_id, database))


def _report(experiment_id: str, database: Session) -> str:
    record = _get(experiment_id, database)
    if record.report is None:
        raise _error(409, "report_unavailable", "This experiment has no completed report")
    return record.report


@router.get("/{experiment_id}/report")
def get_experiment_report(experiment_id: Identifier, database: Database) -> Response:
    return Response(content=_report(experiment_id, database), media_type="application/json")


@router.get("/{experiment_id}/report/uncertainty")
def get_experiment_uncertainty(
    experiment_id: Identifier,
    database: Database,
    scenario: str = "base",
    searches: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
) -> Response:
    report = _report(experiment_id, database)
    try:
        diagnostic = diagnose_folds(json.loads(report), scenario, searches=searches)
    except (ValueError, DecimalException) as error:
        raise _error(422, "invalid_experiment_diagnostic", str(error)) from error
    return Response(content=encode_json(diagnostic), media_type="application/json")


@router.post("/{experiment_id}/cancel")
def cancel_experiment(experiment_id: Identifier, database: Database) -> ExperimentView:
    database.execute(
        update(ExperimentRecord)
        .where(ExperimentRecord.id == experiment_id)
        .where(ExperimentRecord.status.in_(("queued", "running")))
        .values(status="cancelled")
    )
    database.commit()
    return ExperimentView.model_validate(_get(experiment_id, database))


@router.post("/{experiment_id}/retry")
def retry_experiment(experiment_id: Identifier, database: Database) -> ExperimentView:
    retry(database, _get(experiment_id, database))
    database.commit()
    return ExperimentView.model_validate(_get(experiment_id, database))


@router.post("/{experiment_id}/replay", status_code=202, responses={200: {"model": RunView}})
def replay_proposal(
    experiment_id: Identifier, request: Request, response: Response, database: Database
) -> RunView:
    record = _get(experiment_id, database)
    if record.status != "completed" or record.report is None:
        raise _error(409, "report_unavailable", "This experiment has no completed report")
    dataset = database.get(DatasetRecord, record.dataset_id)
    if dataset is None or dataset.archived:
        raise _error(409, "dataset_unavailable", "Restore the development dataset before replay")
    try:
        report = json.loads(record.report)
        configuration = json.loads(record.configuration)
        moving = "period_grid" in configuration
        identity = identify(
            dataset.sha256,
            dataset.instrument,
            dataset.replay_format,
            parse_experiment(configuration),
        )
        if digest(asdict(identity)) != experiment_id:
            raise ValueError
        if report["experiment_id"] != experiment_id or digest(report["identity"]) != experiment_id:
            raise ValueError
        selected = proposal_parameters(report, moving=moving)
    except (ValueError, KeyError, TypeError) as error:
        raise _error(409, "candidate_unavailable", "No eligible proposal to replay") from error
    submission = RunSubmission(
        dataset_id=record.dataset_id,
        strategy="moving-average" if moving else "close-threshold",
        parameters={**configuration["parameters"], **selected},
    )
    return submit_run(submission, request, response, database)
