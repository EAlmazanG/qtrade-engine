import json
from datetime import datetime, timedelta
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from qtrade_adapters.kraken import TradeHour, closed_hours
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    ResearchSourceFormat,
    load_equity_source,
)
from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member
from sqlalchemy.orm import Session

from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import read_equity_bundle, read_hourly_source


def hourly_rows(db: Session, record: DatasetRecord) -> dict[datetime, TradeHour]:
    fmt = record.source_format
    if fmt != "kraken-ohlc-rest" and fmt != "kraken-ohlcvt":
        raise ValueError("Incompatible frequency")
    raw = read_hourly_source(db, record)
    return {hour.candle.opened_at: hour for hour in closed_hours(raw, record.instrument, fmt)}


def serialize_hour(hour: TradeHour) -> str:
    bar = hour.candle
    return ",".join(
        map(
            str,
            (
                int(bar.opened_at.timestamp()),
                bar.opening,
                bar.high,
                bar.low,
                bar.closing,
                bar.volume,
                hour.count,
            ),
        )
    )


def resize(
    db: Session, base: DatasetRecord, source: DatasetRecord, start: datetime, stop: datetime
) -> tuple[bytes, ResearchSourceFormat]:
    if start >= stop or base.instrument != source.instrument:
        raise ValueError("Invalid range")
    fmt = source.source_format
    if fmt != EQUITY_DAILY_FORMAT and fmt != EQUITY_SERIES_FORMAT and fmt != EQUITY_FORMAT:
        rows = hourly_rows(db, base)
        if base.id != source.id:
            extra = hourly_rows(db, source)
            for stamp in rows.keys() & extra.keys():
                if rows[stamp] != extra[stamp]:
                    raise ValueError("Conflicting bars")
            rows = extra | rows
        chosen = sorted(stamp for stamp in rows if start <= stamp < stop)
        if not chosen or chosen[0] != start or chosen[-1] + timedelta(hours=1) != stop:
            raise ValueError("Missing hourly coverage")
        return (
            "\n".join(serialize_hour(rows[stamp]) for stamp in chosen) + "\n"
        ).encode(), "kraken-ohlcvt"

    raw = read_equity_bundle(db, source)
    history, provider, feed = load_equity_source(raw, source.instrument, fmt)
    if source.id != base.id:
        original = base.source_format
        if (
            original != EQUITY_DAILY_FORMAT
            and original != EQUITY_SERIES_FORMAT
            and original != EQUITY_FORMAT
        ) or (original == EQUITY_DAILY_FORMAT) != (fmt == EQUITY_DAILY_FORMAT):
            raise ValueError("Incompatible frequency")
        previous, prior_provider, prior_feed = load_equity_source(
            read_equity_bundle(db, base), base.instrument, original
        )
        if (provider, feed) != (prior_provider, prior_feed):
            raise ValueError("Incompatible provider or feed")
        if (
            tuple(item for item in history if previous[0].day <= item.day <= previous[-1].day)
            != previous
        ):
            raise ValueError("Incompatible sessions")
    days = [item.day.isoformat() for item in history if start.date() <= item.day < stop.date()]
    if (
        not days
        or start.date() < history[0].day
        or (stop - timedelta(days=1)).date() > history[-1].day
    ):
        raise ValueError("Missing sessions")
    if len(days) == len(history):
        return raw, fmt
    daily = fmt == EQUITY_DAILY_FORMAT
    name = "manifest.json" if daily else "series.json"
    result = BytesIO()
    with ZipFile(BytesIO(raw)) as archive, ZipFile(result, "w") as output:
        metadata = json.loads(read_zip_member(archive, name, MAX_BUNDLE_BYTES))
        series = metadata["series"] if daily else metadata
        series["sessions"] = days
        kept = set(days)
        actions = series["corporate_actions"]
        for key, field in (("splits", "effective_date"), ("dividends", "ex_date")):
            actions[key] = [event for event in actions[key] if event[field] in kept]
        if daily:
            metadata["market_hours"] = {day: metadata["market_hours"][day] for day in days}
        output.writestr(ZipInfo(name), json.dumps(metadata, sort_keys=True).encode())
        members = ["source.zip"] if daily else [f"sessions/{day}.zip" for day in days]
        for member in members:
            output.writestr(ZipInfo(member), read_zip_member(archive, member, MAX_BUNDLE_BYTES))
    return result.getvalue(), fmt
