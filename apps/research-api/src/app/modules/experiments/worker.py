import csv
import json
import logging
import os
from decimal import DecimalException
from time import monotonic

from duckdb import DuckDBPyConnection
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    encode_json,
    load_equity_history,
)
from qtrade_research.experiment import (
    ExperimentCancelledError,
    identify,
    run_equity_experiment,
    run_normalized_experiment,
)
from qtrade_research.experiment_spec import parse_experiment
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import read_dataset, read_equity_bundle
from app.modules.experiments.model import ExperimentRecord

logger = logging.getLogger(__name__)


def recover_experiments(sessions: sessionmaker[Session]) -> None:
    with sessions.begin() as database:
        database.execute(
            update(ExperimentRecord)
            .where(ExperimentRecord.status == "running")
            .values(status="queued", completed_replays=0)
        )


def process_experiment(
    sessions: sessionmaker[Session], market: DuckDBPyConnection | None = None
) -> bool:
    queued = (
        select(ExperimentRecord.id)
        .where(ExperimentRecord.status == "queued")
        .order_by(ExperimentRecord.created_at, ExperimentRecord.id)
        .limit(1)
        .scalar_subquery()
    )
    with sessions.begin() as database:
        experiment_id = database.scalar(
            update(ExperimentRecord)
            .where(ExperimentRecord.id == queued)
            .values(status="running")
            .returning(ExperimentRecord.id)
        )
    if experiment_id is None:
        return False

    running = update(ExperimentRecord).where(
        ExperimentRecord.id == experiment_id, ExperimentRecord.status == "running"
    )
    completed = 0
    next_update = 0.0

    def checkpoint() -> None:
        nonlocal completed, next_update
        completed += 1
        now = monotonic()
        if now < next_update:
            return
        next_update = now + 0.1
        with sessions.begin() as database:
            updated = database.scalar(
                running.values(completed_replays=completed).returning(ExperimentRecord.id)
            )
            if updated is None:
                raise ExperimentCancelledError

    def poll() -> None:
        with sessions() as db:
            if (
                db.scalar(
                    select(ExperimentRecord.status).where(ExperimentRecord.id == experiment_id)
                )
                != "running"
            ):
                raise ExperimentCancelledError

    report = None
    error_code = None
    try:
        with sessions() as database:
            run = database.get_one(ExperimentRecord, experiment_id)
            dataset = database.get_one(DatasetRecord, run.dataset_id)
            source_format = dataset.replay_format
            if (
                source_format == EQUITY_FORMAT
                or source_format == EQUITY_SERIES_FORMAT
                or source_format == EQUITY_DAILY_FORMAT
            ):
                raw = read_equity_bundle(database, dataset)
                candles = None
            else:
                candles = read_dataset(database, dataset, market)
                raw = None
            identity = identify(
                dataset.sha256,
                dataset.instrument,
                dataset.replay_format,
                parse_experiment(json.loads(run.configuration)),
            )
        workers = int(os.environ.get("QTRADE_RESEARCH_WORKERS", "0"))
        if raw is not None and (
            source_format == EQUITY_FORMAT
            or source_format == EQUITY_SERIES_FORMAT
            or source_format == EQUITY_DAILY_FORMAT
        ):
            equity = load_equity_history(raw, identity.instrument, source_format)
            result = run_equity_experiment(
                equity, identity, checkpoint=checkpoint, workers=workers, poll=poll
            )
        else:
            assert candles is not None
            result = run_normalized_experiment(
                candles, identity, checkpoint=checkpoint, workers=workers, poll=poll
            )
        if result.experiment_id == experiment_id:
            report = encode_json(result)
        else:
            error_code = "experiment_identity_changed"
    except ExperimentCancelledError:
        return True
    except (ValueError, DecimalException, csv.Error):
        error_code = "invalid_experiment_data"
    except Exception:
        logger.exception("Experiment failed: %s", experiment_id)
        error_code = "experiment_failed"

    with sessions.begin() as database:
        database.execute(
            running.values(
                status="completed" if report is not None else "failed",
                report=report,
                error_code=error_code,
                completed_replays=completed,
            )
        )
    return True
