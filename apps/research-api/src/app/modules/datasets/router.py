import csv
import re
from base64 import b64decode
from binascii import Error as Base64Error
from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, ValidationError
from qtrade_adapters.kraken import load_hourly
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    ResearchSourceFormat,
    load_equity_history,
)
from qtrade_research.equity_daily import pack_equity_daily
from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db.session import get_session
from app.modules.datasets.editing import resize
from app.modules.datasets.model import PATTERN_FORMATS, DatasetRecord, PatternFormat
from app.modules.datasets.storage import (
    publish_equity_bundle,
    publish_snapshot,
    register_instrument,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])
MAX_DATASET_BYTES = 16 * 1024 * 1024
MAX_DAILY_REQUEST_BYTES = 24 * 1024 * 1024
Instrument = Annotated[str, Query(max_length=16)]
DatasetId = Annotated[str, Query(pattern=r"^[0-9a-f]{64}$")]
Database = Annotated[Session, Depends(get_session)]


class DatasetView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sha256: str
    instrument: str
    source_format: ResearchSourceFormat | PatternFormat
    candle_count: int
    first_opened_at: datetime
    last_closed_at: datetime


class DatasetPage(BaseModel):
    items: list[DatasetView]
    next_cursor: str | None


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status, detail={"code": code, "message": message, "request_id": uuid4().hex}
    )


class DailyImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    archive_base64: str
    manifest: str


async def _read_upload(request: Request, expected_type: str, limit: int) -> bytes:
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != expected_type:
        raise _error(415, "unsupported_media_type", f"Send dataset input as {expected_type}")
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > limit:
            raise _error(413, "dataset_too_large", "The upload exceeds the size limit")
        payload.extend(chunk)
    return bytes(payload)


def _register(
    payload: bytes, instrument: str, source_format: ResearchSourceFormat, database: Session
) -> tuple[DatasetView, bool]:
    digest = sha256(payload).hexdigest()
    dataset_id = sha256(f"{instrument}\n{source_format}\n{digest}".encode()).hexdigest()
    existing = database.get(DatasetRecord, dataset_id)
    if existing is not None:
        if existing.archived:
            existing.archived = False
            database.commit()
        return DatasetView.model_validate(existing), False
    database.rollback()

    try:
        if (
            source_format == EQUITY_FORMAT
            or source_format == EQUITY_SERIES_FORMAT
            or source_format == EQUITY_DAILY_FORMAT
        ):
            history = load_equity_history(payload, instrument, source_format)
            count = sum(len(session.candles) for session in history)
            first, last = history[0].candles[0], history[-1].candles[-1]
        else:
            dataset = load_hourly(payload, instrument, source_format)
            count = len(dataset.candles)
            first, last = dataset.candles[0], dataset.candles[-1]
    except (ValueError, OSError, csv.Error) as error:
        message = (
            str(error)
            if source_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT)
            else "The file is not valid hourly market data"
        )
        raise _error(422, "invalid_dataset", message) from error

    snapshot = None
    if (
        source_format == EQUITY_FORMAT
        or source_format == EQUITY_SERIES_FORMAT
        or source_format == EQUITY_DAILY_FORMAT
    ):
        publish_equity_bundle(database, dataset_id, payload)
    else:
        snapshot = publish_snapshot(database, dataset_id, instrument, payload, dataset)
    statement = (
        insert(DatasetRecord)
        .values(
            id=dataset_id,
            sha256=digest,
            instrument=instrument,
            source_format=source_format,
            candle_count=count,
            first_opened_at=first.opened_at.isoformat(),
            last_closed_at=last.closed_at.isoformat(),
        )
        .on_conflict_do_nothing(index_elements=[DatasetRecord.id])
        .returning(DatasetRecord.id)
    )
    created = database.scalar(statement) is not None
    if created and snapshot is not None:
        register_instrument(database, instrument)
        database.add(snapshot)
    database.commit()
    record = database.get_one(DatasetRecord, dataset_id)
    return DatasetView.model_validate(record), created


@router.post("", status_code=201, responses={200: {"model": DatasetView}})
async def register_dataset(
    request: Request,
    response: Response,
    instrument: Instrument,
    source_format: ResearchSourceFormat,
    database: Database,
) -> DatasetView:
    payload = await _read_upload(request, "application/octet-stream", MAX_DATASET_BYTES)
    result, created = await run_in_threadpool(
        _register, payload, instrument, source_format, database
    )
    response.status_code = 201 if created else 200
    response.headers["Location"] = request.url_for("get_dataset", dataset_id=result.id).path
    return result


def _import_daily(payload: bytes, instrument: str, database: Session) -> tuple[DatasetView, bool]:
    try:
        submission = DailyImport.model_validate_json(payload)
        archive = b64decode(submission.archive_base64, validate=True)
        bundle = pack_equity_daily(archive, submission.manifest.encode(), instrument)
    except ValidationError as error:
        raise _error(
            422, "invalid_dataset", "Provide a calendar manifest and encoded LEAN ZIP"
        ) from error
    except Base64Error as error:
        raise _error(422, "invalid_dataset", "The LEAN ZIP encoding is invalid") from error
    except ValueError as error:
        raise _error(422, "invalid_dataset", str(error)) from error
    return _register(bundle, instrument, EQUITY_DAILY_FORMAT, database)


@router.post("/import-daily", status_code=201, responses={200: {"model": DatasetView}})
async def import_daily(
    request: Request, response: Response, instrument: Instrument, database: Database
) -> DatasetView:
    payload = await _read_upload(request, "application/json", MAX_DAILY_REQUEST_BYTES)
    result, created = await run_in_threadpool(_import_daily, payload, instrument, database)
    response.status_code = 201 if created else 200
    response.headers["Location"] = request.url_for("get_dataset", dataset_id=result.id).path
    return result


@router.get("")
def list_datasets(
    database: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    after: DatasetId | None = None,
    archived: bool = False,
    include_patterns: bool = False,
    market: Literal["crypto"] | None = None,
    symbol: Annotated[str | None, Query(max_length=16)] = None,
) -> DatasetPage:
    statement = select(DatasetRecord).where(DatasetRecord.archived == archived).limit(limit + 1)
    if not include_patterns or market == "crypto":
        statement = statement.where(DatasetRecord.source_format.not_in(PATTERN_FORMATS))
    if market == "crypto":
        statement = statement.where(
            DatasetRecord.source_format.not_in(
                (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT)
            )
        )
    prefix = symbol.strip().upper() if symbol else ""
    if prefix:
        statement = statement.where(
            DatasetRecord.instrument.startswith(prefix, autoescape=True)
        ).order_by(DatasetRecord.last_closed_at.desc(), DatasetRecord.id)
        if after is not None:
            cursor = database.get(DatasetRecord, after)
            if cursor is None or not cursor.instrument.startswith(prefix):
                raise _error(422, "invalid_cursor", "Search again to refresh the history list")
            statement = statement.where(
                or_(
                    DatasetRecord.last_closed_at < cursor.last_closed_at,
                    and_(
                        DatasetRecord.last_closed_at == cursor.last_closed_at,
                        DatasetRecord.id > after,
                    ),
                )
            )
    else:
        statement = statement.order_by(DatasetRecord.id)
        if after is not None:
            statement = statement.where(DatasetRecord.id > after)
    records = database.scalars(statement).all()
    return DatasetPage(
        items=[DatasetView.model_validate(record) for record in records[:limit]],
        next_cursor=records[limit - 1].id if len(records) > limit else None,
    )


@router.get("/{dataset_id}")
def get_dataset(dataset_id: str, database: Database) -> DatasetView:
    if not re.fullmatch(r"[0-9a-f]{64}", dataset_id):
        raise _error(404, "dataset_not_found", "Dataset not found")
    record = database.get(DatasetRecord, dataset_id)
    if record is None:
        raise _error(404, "dataset_not_found", "Dataset not found")
    return DatasetView.model_validate(record)


class HistoryRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    start: datetime
    stop: datetime


@router.post("/{dataset_id}/resize")
def resize_history(dataset_id: str, body: HistoryRange, database: Database) -> DatasetView:
    base = database.get(DatasetRecord, dataset_id)
    source = database.get(DatasetRecord, body.source_id)
    if base is None or source is None or source.archived or base.archived:
        raise _error(404, "dataset_not_found", "Dataset not found")
    for bound in (body.start, body.stop):
        if (
            bound.tzinfo is None
            or bound.astimezone(UTC) != bound.replace(tzinfo=UTC)
            or bound.minute
            or bound.second
            or bound.microsecond
            or (base.source_format.startswith("us-equity") and bound.hour)
        ):
            raise _error(422, "invalid_bounds", "Use whole UTC hours or complete equity sessions.")
    try:
        raw, fmt = resize(database, base, source, body.start, body.stop)
        if len(raw) > MAX_DATASET_BYTES:
            raise ValueError("Too large")
    except (ValueError, OSError, csv.Error) as error:
        raise _error(
            422, "invalid_coverage", "Choose a covered range with matching data and no gaps."
        ) from error
    return _register(raw, base.instrument, fmt, database)[0]


class Visibility(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    archived: bool


@router.post("/{dataset_id}/visibility")
def change_visibility(dataset_id: str, body: Visibility, database: Database) -> DatasetView:
    source = database.get(DatasetRecord, dataset_id)
    if source is None:
        raise _error(404, "dataset_not_found", "Dataset not found")
    source.archived = body.archived
    database.commit()
    return DatasetView.model_validate(source)
