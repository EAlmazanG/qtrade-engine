import json
import re
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import DecimalException
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints
from qtrade_research.backtest import (
    ParameterValidationError,
    StrategyId,
    create_manifest,
    encode_json,
    identify_run,
    validate_parameters,
)
from qtrade_research.strategy_schema import strategy_catalog
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.modules.datasets.model import DatasetRecord
from app.modules.runs.model import RunRecord, RunStatus

router = APIRouter(tags=["research runs"])
Database = Annotated[Session, Depends(get_session)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class RunSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: Identifier
    strategy: StrategyId
    parameters: dict[str, object]


class RunView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    status: RunStatus
    created_at: datetime
    error_code: str | None


class RunPage(BaseModel):
    items: list[RunView]
    next_cursor: str | None


def _error(status: int, code: str, message: str, *, field: str | None = None) -> HTTPException:
    return HTTPException(
        status, detail={"code": code, "message": message, "request_id": uuid4().hex, "field": field}
    )


def _get_run(run_id: str, database: Session) -> RunRecord:
    record = database.get(RunRecord, run_id) if re.fullmatch(r"[0-9a-f]{64}", run_id) else None
    if record is None:
        raise _error(404, "run_not_found", "Run not found")
    return record


@router.get("/strategies")
def list_strategies() -> dict[str, object]:
    return {"items": strategy_catalog()}


@router.post("/runs", status_code=202, responses={200: {"model": RunView}})
def submit_run(
    submission: RunSubmission, request: Request, response: Response, database: Database
) -> RunView:
    dataset = database.get(DatasetRecord, submission.dataset_id)
    if dataset is None:
        raise _error(404, "dataset_not_found", "Dataset not found")
    try:
        parameters = validate_parameters(submission.parameters, submission.strategy)
        manifest = create_manifest(
            dataset.sha256, dataset.instrument, dataset.source_format, parameters
        )
    except ParameterValidationError as error:
        raise _error(422, "invalid_parameters", str(error), field=error.field) from error
    except (ValueError, DecimalException) as error:
        raise _error(422, "invalid_parameters", str(error)) from error

    run_id = identify_run(manifest)
    database.execute(
        insert(RunRecord)
        .values(
            id=run_id,
            dataset_id=dataset.id,
            status="queued",
            created_at=datetime.now(UTC).isoformat(),
            parameters=encode_json(submission.parameters),
            manifest=encode_json(asdict(manifest)),
        )
        .on_conflict_do_nothing(index_elements=[RunRecord.id])
    )
    database.commit()
    record = _get_run(run_id, database)
    response.headers["Location"] = request.url_for("get_run", run_id=run_id).path
    response.status_code = 202 if record.status in ("queued", "running") else 200
    return RunView.model_validate(record)


@router.get("/runs")
def list_runs(
    database: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    after: Identifier | None = None,
) -> RunPage:
    statement = select(RunRecord).order_by(RunRecord.id).limit(limit + 1)
    if after is not None:
        statement = statement.where(RunRecord.id > after)
    records = database.scalars(statement).all()
    return RunPage(
        items=[RunView.model_validate(record) for record in records[:limit]],
        next_cursor=records[limit - 1].id if len(records) > limit else None,
    )


@router.get("/runs/{run_id}")
def get_run(run_id: str, database: Database) -> RunView:
    return RunView.model_validate(_get_run(run_id, database))


@router.get("/runs/{run_id}/report")
def get_report(run_id: str, database: Database) -> Response:
    record = _get_run(run_id, database)
    if record.report is None:
        raise _error(409, "report_unavailable", "This run has no completed report")
    return Response(content=record.report, media_type="application/json")


@router.get("/runs/{run_id}/summary")
def get_summary(run_id: str, database: Database) -> dict[str, object]:
    record = _get_run(run_id, database)
    if record.report is None:
        raise _error(409, "report_unavailable", "This run has no completed report")
    report = json.loads(record.report)
    result = report["result"]
    return {
        "run_id": run_id,
        "manifest": report["manifest"],
        "first_opened_at": report["first_opened_at"],
        "last_closed_at": report["last_closed_at"],
        "candle_count": report["candle_count"],
        "net_return": result["net_return"],
        "max_drawdown": result["max_drawdown"],
        "net_pnl": result["net_pnl"],
        "total_cost": result["total_cost"],
        "fill_count": len(result["fills"]),
    }
