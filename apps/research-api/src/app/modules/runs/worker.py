import csv
import json
import logging
import signal
from decimal import DecimalException
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from threading import Event

from duckdb import DuckDBPyConnection
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    create_manifest,
    encode_json,
    load_equity_history,
    parse_parameters,
    run_equity_sessions,
    run_normalized,
)
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.session import SessionLocal, engine
from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import open_market_reader, read_dataset, read_equity_bundle
from app.modules.experiments.worker import process_experiment, recover_experiments
from app.modules.pattern_worker import process_pattern, recover_patterns
from app.modules.runs.model import RunRecord, RunSummaryRecord

logger = logging.getLogger(__name__)


class InvalidRunManifestError(ValueError):
    pass


def recover_interrupted(sessions: sessionmaker[Session]) -> None:
    with sessions.begin() as database:
        database.execute(
            update(RunRecord).where(RunRecord.status == "running").values(status="queued")
        )


def process_next(sessions: sessionmaker[Session], market: DuckDBPyConnection | None = None) -> bool:
    queued = (
        select(RunRecord.id)
        .where(RunRecord.status == "queued")
        .order_by(RunRecord.created_at, RunRecord.id)
        .limit(1)
        .scalar_subquery()
    )
    with sessions.begin() as database:
        run_id = database.scalar(
            update(RunRecord)
            .where(RunRecord.id == queued)
            .values(status="running")
            .returning(RunRecord.id)
        )
    if run_id is None:
        return False

    summary = None
    report = None
    error_code = None
    try:
        with sessions() as database:
            run = database.get_one(RunRecord, run_id)
            dataset = database.get_one(DatasetRecord, run.dataset_id)
            stored = json.loads(run.manifest)
            strategy = stored.get("strategy") if isinstance(stored, dict) else None
            if strategy not in ("close-threshold", "moving-average"):
                raise InvalidRunManifestError("Unsupported stored strategy")
            manifest = create_manifest(
                dataset.sha256,
                dataset.instrument,
                dataset.replay_format,
                parse_parameters(run.parameters.encode(), strategy),
            )
            stored_manifest = run.manifest
            if (
                dataset.replay_format == EQUITY_FORMAT
                or dataset.replay_format == EQUITY_SERIES_FORMAT
                or dataset.replay_format == EQUITY_DAILY_FORMAT
            ):
                raw = read_equity_bundle(database, dataset)
                source_format = dataset.replay_format
                candles = None
            else:
                candles = read_dataset(database, dataset, market)
                raw = None
                source_format = None

        if raw is not None and source_format is not None:
            result = run_equity_sessions(
                load_equity_history(raw, manifest.instrument, source_format), manifest
            )
        else:
            assert candles is not None
            result = run_normalized(candles, manifest)
        if result.run_id == run_id and encode_json(result.manifest) == stored_manifest:
            summary = encode_json(
                {
                    "run_id": run_id,
                    "manifest": result.manifest,
                    "first_opened_at": result.first_opened_at,
                    "last_closed_at": result.last_closed_at,
                    "candle_count": result.candle_count,
                    "net_return": result.result.net_return,
                    "max_drawdown": result.result.max_drawdown,
                    "net_pnl": result.result.net_pnl,
                    "total_cost": result.result.total_cost,
                    "fill_count": len(result.result.fills),
                }
            )
            report = encode_json(result)
        else:
            error_code = "run_identity_changed"
    except (InvalidRunManifestError, json.JSONDecodeError):
        error_code = "run_identity_changed"
    except (ValueError, DecimalException, csv.Error):
        error_code = "invalid_run_data"
    except Exception:
        logger.exception("Research run failed: %s", run_id)
        error_code = "run_failed"

    with sessions.begin() as database:
        database.execute(
            update(RunRecord)
            .where(RunRecord.id == run_id)
            .values(
                status="completed" if report is not None else "failed",
                report=report,
                error_code=error_code,
            )
        )
        if report is not None and summary is not None:
            database.add(RunSummaryRecord(run_id=run_id, payload=summary))
    return True


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    database_file = engine.url.database
    if (
        engine.url.get_backend_name() != "sqlite"
        or not database_file
        or database_file == ":memory:"
    ):
        raise SystemExit("The research worker requires a local SQLite file")

    shutdown = Event()

    def stop(_signum: int, _frame: object) -> None:
        shutdown.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    lock_path = Path(database_file).resolve().with_suffix(".worker.lock")
    with lock_path.open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A research worker already owns this SQLite file") from None

        recover_interrupted(SessionLocal)
        recover_experiments(SessionLocal)
        recover_patterns(SessionLocal)
        logger.info("Research worker ready")
        with open_market_reader() as market:
            while not shutdown.is_set():
                ran_backtest = process_next(SessionLocal, market)
                ran_experiment = not shutdown.is_set() and process_experiment(SessionLocal, market)
                ran_pattern = not shutdown.is_set() and process_pattern(SessionLocal)
                if not ran_backtest and not ran_experiment and not ran_pattern:
                    shutdown.wait(0.5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
