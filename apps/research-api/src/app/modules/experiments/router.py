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
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.modules.datasets.model import DatasetRecord
from app.modules.experiments.model import ExperimentRecord, ExperimentStatus

router = APIRouter(prefix="/experiments", tags=["research experiments"])
Database = Annotated[Session, Depends(get_session)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ExperimentSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    dataset = database.get(DatasetRecord, submission.dataset_id)
    if dataset is None:
        raise _error(404, "dataset_not_found", "Dataset not found")
    try:
        spec = parse_experiment(submission.configuration)
        if dataset.source_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT):
            quantity = spec.parameters.order_quantity
            if quantity != quantity.to_integral_value():
                raise ValueError("Equity experiments require a whole-share order quantity")
        _, planned, _ = check_budget(dataset.candle_count, spec)
        identity = identify(dataset.sha256, dataset.instrument, dataset.source_format, spec)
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
