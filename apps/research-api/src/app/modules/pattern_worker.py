import logging
from collections.abc import Callable
from decimal import Decimal
from hashlib import sha256

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    encode_json,
    load_equity_history,
)
from qtrade_research.pattern_lab import Sample, study
from qtrade_research.pattern_robustness import evaluate
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import read_dataset, read_equity_bundle
from app.modules.pattern_archive import unpack
from app.modules.pattern_model import PatternJob
from app.modules.pattern_router import Submission


class CancelledError(Exception):
    pass


def load_samples(db: Session, data: DatasetRecord) -> list[Sample]:
    fmt = data.source_format
    if fmt in ("pattern-hourly", "pattern-daily"):
        symbol, kind, observations = unpack(read_equity_bundle(db, data))
        if (symbol, kind) != (data.instrument, fmt):
            raise ValueError("Unexpected history identity")
        return observations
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
    return samples


def analyze(db: Session, body: Submission, poll: Callable[[], None]) -> str:
    data = db.get_one(DatasetRecord, body.dataset_id)
    symbol, digest, fmt = data.instrument, data.sha256, data.source_format
    if body.robustness:
        options = body.robustness
        plan = options.plan()
        ids = (body.dataset_id, *options.additional)
        family = plan.family(fmt, body.combination, len(ids), body.studies)
        config = {
            "version": 4,
            "instrument": symbol,
            "source": fmt,
            "first": data.first_opened_at,
            "last": data.last_closed_at,
            "bars": data.candle_count,
            "method": "paired-development-70-30-v1",
            **body.model_dump(mode="json"),
        }
        assets = []
        for key in ids:
            poll()
            item = db.get_one(DatasetRecord, key)
            samples = load_samples(db, item)
            meta = {
                "id": key,
                "instrument": item.instrument,
                "sha256": item.sha256,
                "first": item.first_opened_at,
                "last": item.last_closed_at,
                "bars": len(samples),
            }
            db.rollback()
            reports = evaluate(
                samples, fmt, body.combination, plan, float(body.cost_bps), family, poll
            )
            assets.append({**meta, "reports": reports})
            del samples
        fingerprint = sha256(
            encode_json([config, [a["sha256"] for a in assets]]).encode()
        ).hexdigest()
        return encode_json(
            {
                "id": fingerprint,
                "config": config,
                "family_size": family,
                "assets": assets,
                "results": [],
            }
        )
    samples = load_samples(db, data)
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
            if fmt in (EQUITY_DAILY_FORMAT, "pattern-daily")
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
