import csv
import json
import logging
from dataclasses import asdict
from decimal import DecimalException

from duckdb import DuckDBPyConnection
from qtrade_research.backtest import EQUITY_FORMAT, EQUITY_SERIES_FORMAT, encode_json
from qtrade_research.experiment import ExperimentCancelledError, identify, run_normalized_experiment
from qtrade_research.experiment_spec import parse_experiment
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import read_dataset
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

    def checkpoint() -> None:
        nonlocal completed
        completed += 1
        with sessions.begin() as database:
            updated = database.scalar(
                running.values(completed_replays=completed).returning(ExperimentRecord.id)
            )
            if updated is None:
                raise ExperimentCancelledError

    report = None
    error_code = None
    try:
        with sessions() as database:
            run = database.get_one(ExperimentRecord, experiment_id)
            dataset = database.get_one(DatasetRecord, run.dataset_id)
            if (
                dataset.source_format == EQUITY_FORMAT
                or dataset.source_format == EQUITY_SERIES_FORMAT
            ):
                raise ValueError("Unsupported dataset for walk-forward experiments")
            candles = read_dataset(database, dataset, market)
            identity = identify(
                dataset.sha256,
                dataset.instrument,
                dataset.source_format,
                parse_experiment(json.loads(run.configuration)),
            )
        result = run_normalized_experiment(candles, identity, checkpoint=checkpoint)
        if result.experiment_id == experiment_id:
            report = encode_json(asdict(result))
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
