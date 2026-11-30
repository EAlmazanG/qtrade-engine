import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from qtrade_engine.backtest import Candle

MARKET_ZONE = ZoneInfo("America/New_York")
MINUTE = timedelta(minutes=1)
Feed = Literal["iex", "sip"]


@dataclass(frozen=True)
class Session:
    day: date
    opens_at: datetime
    closes_at: datetime

    def __post_init__(self) -> None:
        if (
            any(
                stamp.utcoffset() != timedelta(0)
                or stamp.second
                or stamp.microsecond
                or stamp.astimezone(MARKET_ZONE).date() != self.day
                for stamp in (self.opens_at, self.closes_at)
            )
            or not self.opens_at < self.closes_at
        ):
            raise ValueError("Invalid regular market session")

    def contains(self, candle: Candle) -> bool:
        return self.opens_at <= candle.opened_at and candle.closed_at <= self.closes_at


@dataclass(frozen=True)
class Observation:
    symbol: str
    candle: Candle
    received_at: datetime | None

    def __post_init__(self) -> None:
        if self.received_at is not None and (
            self.received_at.utcoffset() != timedelta(0) or self.received_at < self.candle.closed_at
        ):
            raise ValueError("A minute bar cannot be received before it closes")


def parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Expected an market-data timestamp")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Expected a timestamp with an offset")
    return parsed.astimezone(UTC)


def validate_symbols(values: list[str]) -> tuple[str, ...]:
    symbols = tuple(sorted(set(values)))
    if not 1 <= len(symbols) <= 30 or any(
        not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", symbol) for symbol in symbols
    ):
        raise ValueError("Provide between one and 30 uppercase US equity symbols")
    return symbols


def _decimal(value: object) -> Decimal:
    if type(value) is int or isinstance(value, (str, Decimal)):
        return Decimal(value)
    raise ValueError("Bars require decimal prices and volume")


def parse_minute_bar(row: object) -> Candle:
    if not isinstance(row, dict):
        raise ValueError("Invalid market-data bar")
    opened = parse_timestamp(row.get("t"))
    if opened.second or opened.microsecond:
        raise ValueError("Expected a minute-aligned bar")
    return Candle(
        opened, opened + MINUTE, *(_decimal(row.get(field)) for field in ("o", "h", "l", "c", "v"))
    )
