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
from qtrade_research.pattern_archive import SESSION_ARCHIVES, read_history
from qtrade_research.pattern_lab import Sample, native_block, study
from qtrade_research.pattern_links import Link
from qtrade_research.pattern_robustness import evaluate
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.modules.datasets.model import PATTERN_FORMATS, DatasetRecord
from app.modules.datasets.series_catalog import describe
from app.modules.datasets.storage import read_dataset, read_equity_bundle
from app.modules.jobs import claim
from app.modules.pattern_model import PatternJob
from app.modules.pattern_router import Submission


class CancelledError(Exception):
    pass


def load_samples(
    db: Session, data: DatasetRecord, calendars: dict[str, str | None] | None = None
) -> list[Sample]:
    fmt = data.source_format
    if fmt in PATTERN_FORMATS:
        history = read_history(read_equity_bundle(db, data))
        if (history.symbol, history.format) != (data.instrument, fmt):
            raise ValueError("Unexpected history identity")
        if calendars is not None and fmt in SESSION_ARCHIVES:
            calendars[data.id] = history.calendar_sha256
        return history.samples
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


def analyze(
    db: Session, body: Submission, poll: Callable[[], None], checkpoint: Callable[[str, int], None]
) -> str:
    if body.cost_bps is None:
        raise ValueError("Missing resolved study costs")
    data = db.get_one(DatasetRecord, body.dataset_id)
    symbol, digest, fmt = data.instrument, data.sha256, data.source_format
    calendars: dict[str, str | None] = {}
    if body.robustness:
        options = body.robustness
        plan = options.plan()
        ids = (body.dataset_id, *options.additional)
        links = []
        sources = []
        for index, rule in enumerate(body.contexts):
            checkpoint("context", index)
            row = db.get_one(DatasetRecord, rule.dataset_id)
            view = describe(db, [row])[0]
            link = Link(
                view.instrument,
                view.timeframe,
                row.source_format,
                rule.condition,
                rule.max_age_minutes,
            )
            sources.append(view.model_dump(mode="json", exclude={"fee_market"}))
            links.append((link, load_samples(db, row, calendars)))
        family = plan.family(
            fmt, body.combination, len(ids), body.studies, tuple(x.key for x, _ in links)
        )
        config = {
            "version": 5 if links else 4,
            "evidence_version": 3,
            "instrument": symbol,
            "source": fmt,
            "first": data.first_opened_at,
            "last": data.last_closed_at,
            "bars": data.candle_count,
            "method": "linked-closed-once-70-30-v1" if links else "paired-development-70-30-v1",
            **body.model_dump(
                mode="json",
                exclude=(set() if links else {"contexts"})
                | (set() if body.additional_costs else {"additional_costs"})
                | (set() if body.research_plan else {"research_plan"}),
            ),
            **({"context_sources": sources} if links else {}),
        }
        contexts_verified = all(calendars.values())
        assets = []
        for index, key in enumerate(ids, start=len(body.contexts)):
            checkpoint("loading", index)
            item = db.get_one(DatasetRecord, key)
            cost = body.cost_bps
            if body.additional_costs and key != body.dataset_id:
                resolved = body.additional_costs[key]
                if not isinstance(resolved, Decimal):
                    raise ValueError("Missing resolved asset cost")
                cost = resolved
            samples = load_samples(db, item, calendars)
            meta = {
                "id": key,
                "instrument": item.instrument,
                "sha256": item.sha256,
                "first": item.first_opened_at,
                "last": item.last_closed_at,
                "bars": len(samples),
            }
            db.rollback()
            checkpoint("scanning", index)
            reports = evaluate(
                samples,
                fmt,
                body.combination,
                plan,
                float(cost),
                family,
                poll,
                links,
                calendar_verified=contexts_verified and calendars.get(key, "native") is not None,
            )
            assets.append({**meta, "reports": reports})
            del samples
        if calendars:
            config.update(evidence_version=4, calendars=calendars)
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
    checkpoint("loading", 0)
    samples = load_samples(db, data, calendars)
    db.rollback()
    checkpoint("scanning", 0)
    return encode_json(
        study(
            samples,
            symbol,
            fmt,
            digest,
            cost_bps=Decimal(body.cost_bps),
            studies=body.studies,
            calendar_sha256=calendars.get(body.dataset_id),
            research_plan=body.research_plan.model_dump() if body.research_plan else None,
            combination=body.combination,
            parent_id=body.parent_id,
            block_size=native_block(fmt),
            poll=poll,
        )
    )


def recover_patterns(sessions: sessionmaker[Session]) -> None:
    with sessions.begin() as db:
        db.execute(
            update(PatternJob)
            .where(PatternJob.status == "running")
            .values(status="queued", progress=None)
        )


def process_pattern(sessions: sessionmaker[Session]) -> bool:
    claimed = claim(sessions, PatternJob)
    if claimed is None:
        return False
    key, generation = claimed

    def poll() -> None:
        with sessions() as reader:
            current = reader.get_one(PatternJob, key)
            if current.status != "running" or current.generation != generation:
                raise CancelledError

    current = update(PatternJob).where(
        PatternJob.id == key, PatternJob.status == "running", PatternJob.generation == generation
    )
    phase = "configuration"

    def checkpoint(stage: str, completed: int) -> None:
        nonlocal phase
        phase = stage
        progress = {"phase": stage, "completed": completed, "total": total}
        with sessions.begin() as writer:
            if writer.scalar(current.values(progress=progress).returning(PatternJob.id)) is None:
                raise CancelledError

    try:
        with sessions() as db:
            body = Submission.model_validate_json(db.get_one(PatternJob, key).configuration)
            total = (
                1 + len(body.contexts) + (len(body.robustness.additional) if body.robustness else 0)
            )
            report = analyze(db, body, poll, checkpoint)
    except CancelledError:
        return True
    except Exception as exc:
        logging.getLogger(__name__).error(
            "Pattern study %s failed during %s (%s)", key, phase, type(exc).__name__
        )
        with sessions.begin() as db:
            db.execute(current.values(status="failed", error_code=f"{phase}_failed"))
        return True
    with sessions.begin() as db:
        db.execute(
            current.values(
                status="completed",
                report=report,
                progress={"phase": "completed", "completed": total, "total": total},
            )
        )
    return True
