"""Session bounds and declared corporate actions shared by research and replay."""

import json
from datetime import date, time, timedelta
from decimal import Decimal

from qtrade_adapters.equities import MARKET_ZONE, Session, parse_timestamp
from qtrade_engine.equity_ledger import Dividend, Split

MAX_SESSIONS = 252
MAX_ACTIONS = 1000


def _object(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("Unexpected fields in equity series metadata")
    return {field: value[field] for field in fields}


def _day(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError("Expected an ISO equity session date")
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Expected an ISO equity session date")
    return day


def _reference(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError("Expected a source reference for the equity data")
    return value


def parse_series_metadata(
    raw: bytes, symbol: str, *, max_sessions: int = MAX_SESSIONS
) -> tuple[tuple[date, ...], dict[date, Split], dict[date, list[Dividend]]]:
    metadata = _object(
        json.loads(raw),
        {"schema_version", "symbol", "calendar_source", "sessions", "corporate_actions"},
    )
    if type(metadata["schema_version"]) is not int or metadata["schema_version"] != 1:
        raise ValueError("Unsupported equity series manifest version")
    if metadata["symbol"] != symbol:
        raise ValueError("The selected symbol must match the equity series")
    _reference(metadata["calendar_source"])
    dates = metadata["sessions"]
    if not isinstance(dates, list) or not 1 <= len(dates) <= max_sessions:
        raise ValueError(f"Declare one to {max_sessions} equity sessions")
    days = tuple(_day(value) for value in dates)
    if tuple(sorted(set(days))) != days:
        raise ValueError("Declare equity sessions once each in chronological order")
    actions = _object(metadata["corporate_actions"], {"source", "splits", "dividends"})
    _reference(actions["source"])
    splits, dividends = actions["splits"], actions["dividends"]
    if (
        not isinstance(splits, list)
        or not isinstance(dividends, list)
        or len(splits) + len(dividends) > MAX_ACTIONS
    ):
        raise ValueError("Invalid corporate action lists")

    scheduled_splits: dict[date, Split] = {}
    scheduled_dividends: dict[date, list[Dividend]] = {}
    for value in splits:
        entry = _object(value, {"effective_date", "new_shares", "old_shares"})
        day = _day(entry["effective_date"])
        new, old = entry["new_shares"], entry["old_shares"]
        if (
            day not in days
            or day in scheduled_splits
            or type(new) is not int
            or type(old) is not int
        ):
            raise ValueError("Each split requires one declared session and an integer share ratio")
        scheduled_splits[day] = Split(new, old)

    event_ids: set[str] = set()
    for value in dividends:
        entry = _object(value, {"event_id", "ex_date", "pay_date", "amount_per_share"})
        day = _day(entry["ex_date"])
        event_id = _reference(entry["event_id"])
        amount = entry["amount_per_share"]
        if day not in days or event_id in event_ids or not isinstance(amount, str):
            raise ValueError(
                "Each dividend requires a unique ID, declared ex-date and decimal amount"
            )
        event_ids.add(event_id)
        scheduled_dividends.setdefault(day, []).append(
            Dividend(event_id, day, _day(entry["pay_date"]), Decimal(amount))
        )
    return days, scheduled_splits, scheduled_dividends


MAX_DAILY_SESSIONS = 10_000


def parse_calendar(
    metadata: object, symbol: str
) -> tuple[list[Session], dict[date, Split], dict[date, list[Dividend]]]:
    if not isinstance(metadata, dict) or set(metadata) != {"series", "market_hours"}:
        raise ValueError("Declare the series and regular market hours")
    days, splits, dividends = parse_series_metadata(
        json.dumps(metadata["series"]).encode(), symbol, max_sessions=MAX_DAILY_SESSIONS
    )
    hours = metadata["market_hours"]
    if not isinstance(hours, dict) or set(hours) != {day.isoformat() for day in days}:
        raise ValueError("Declare opening and closing times for every market session")
    sessions = []
    for day in days:
        bounds = hours[day.isoformat()]
        if not isinstance(bounds, list) or len(bounds) != 2:
            raise ValueError("Each market session requires an opening and closing timestamp")
        opening, closing = map(parse_timestamp, bounds)
        local_open = opening.astimezone(MARKET_ZONE)
        if (
            local_open.weekday() >= 5
            or local_open.time() != time(9, 30)
            or closing - opening > timedelta(hours=6, minutes=30)
        ):
            raise ValueError("Expected regular US equity market hours")
        sessions.append(Session(day, opening, closing))
    return sessions, splits, dividends
