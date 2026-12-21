import logging
from collections.abc import Callable
from decimal import Decimal

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    encode_json,
    load_equity_history,
)
from qtrade_research.pattern_lab import Sample, study
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import read_dataset, read_equity_bundle
from app.modules.pattern_model import PatternJob
from app.modules.pattern_router import Submission


class CancelledError(Exception):
    pass


def analyze(db: Session, body: Submission, poll: Callable[[], None]) -> str:
    data = db.get_one(DatasetRecord, body.dataset_id)
    fmt = data.source_format
    samples: list[Sample] = []
    if fmt == EQUITY_FORMAT or fmt == EQUITY_SERIES_FORMAT or fmt == EQUITY_DAILY_FORMAT:
        sessions = load_equity_history(read_equity_bundle(db, data), data.instrument, fmt)
        for session in sessions:
            for i, bar in enumerate(session.candles):
                samples.append(
                    Sample(
                        bar,
                        None if fmt == EQUITY_DAILY_FORMAT else i,
                        i == 0,
                        i == 0 and bool(session.split or session.dividends),
                        session_end=i == len(session.candles) - 1,
                    )
                )
    else:
        candles = read_dataset(db, data).candles
        for i, bar in enumerate(candles):
            samples.append(
                Sample(
                    bar,
                    bar.opened_at.hour,
                    reset=i > 0 and candles[i - 1].closed_at != bar.opened_at,
                )
            )
    symbol, digest = data.instrument, data.sha256
    db.rollback()
    return encode_json(
        study(
            samples,
            symbol,
            fmt,
            digest,
            cost_bps=Decimal(body.cost_bps),
            studies=body.studies,
            combination=body.combination,
            parent_id=body.parent_id,
            block_size=7800
            if fmt in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT)
            else 252
            if fmt == EQUITY_DAILY_FORMAT
            else 720,
            poll=poll,
        )
    )


def recover_patterns(sessions: sessionmaker[Session]) -> None:
    with sessions.begin() as db:
        db.execute(update(PatternJob).where(PatternJob.status == "running").values(status="queued"))


def process_pattern(sessions: sessionmaker[Session]) -> bool:
    with sessions.begin() as db:
        queued = (
            select(PatternJob.id)
            .where(PatternJob.status == "queued")
            .order_by(PatternJob.created_at)
            .limit(1)
            .scalar_subquery()
        )
        key = db.scalar(
            update(PatternJob)
            .where(PatternJob.id == queued)
            .values(status="running")
            .returning(PatternJob.id)
        )
    if key is None:
        return False

    def poll() -> None:
        with sessions() as reader:
            if reader.get_one(PatternJob, key).status != "running":
                raise CancelledError

    report = None
    try:
        with sessions() as db:
            body = Submission.model_validate_json(db.get_one(PatternJob, key).configuration)
            report = analyze(db, body, poll)
    except CancelledError:
        return True
    except Exception:
        logging.getLogger(__name__).exception("Pattern study failed %s", key)
    with sessions.begin() as db:
        db.execute(
            update(PatternJob)
            .where(PatternJob.id == key, PatternJob.status == "running")
            .values(status="completed" if report else "failed", report=report)
        )
    return True
