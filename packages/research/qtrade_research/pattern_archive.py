import csv
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
from typing import Literal
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from qtrade_engine.backtest import Candle

from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member
from qtrade_research.equity_calendar import parse_calendar
from qtrade_research.pattern_lab import Sample

PatternFormat = Literal["pattern-daily", "pattern-hourly", "pattern-minute", "pattern-spot-daily"]
SESSION_ARCHIVES = ("pattern-daily", "pattern-minute")
PATTERN_FORMATS = ("pattern-daily", "pattern-hourly", "pattern-minute", "pattern-spot-daily")


@dataclass(frozen=True)
class PatternHistory:
    symbol: str
    format: PatternFormat
    source_sha256: str
    samples: list[Sample]
    calendar_sha256: str | None


def _expected_bars(
    raw: bytes, symbol: str, daily: bool
) -> Iterator[tuple[datetime, datetime, bool, bool, bool]]:
    sessions, splits, dividends = parse_calendar(json.loads(raw), symbol)
    for session in sessions:
        action = session.day in splits or session.day in dividends
        start = session.opens_at
        while start < session.closes_at:
            end = session.closes_at if daily else start + timedelta(minutes=1)
            opening = start == session.opens_at
            yield start, end, opening, end == session.closes_at, opening and action
            start = end


def read_history(raw: bytes) -> PatternHistory:
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("Oversized history")
    with ZipFile(BytesIO(raw)) as z:
        names = sorted(z.namelist())
        if names not in (
            ["bars.csv", "metadata.json"],
            ["bars.csv", "calendar.json", "metadata.json"],
        ):
            raise ValueError("Invalid archive")
        meta = json.loads(read_zip_member(z, "metadata.json", 4096))
        if not isinstance(meta, dict):
            raise ValueError("Invalid history metadata")
        calendar = (
            read_zip_member(z, "calendar.json", MAX_BUNDLE_BYTES)
            if "calendar.json" in names
            else None
        )
        rows = read_zip_member(z, "bars.csv", 32 * 1024 * 1024).decode("ascii")
    symbol, fmt = meta.get("symbol"), meta.get("format")
    if (
        not isinstance(symbol, str)
        or not re.fullmatch(r"[A-Z0-9^][A-Z0-9./-]{0,15}", symbol)
        or fmt not in PATTERN_FORMATS
        or not isinstance(meta.get("source"), str)
        or not meta["source"].strip()
        or not isinstance(meta.get("sha256"), str)
        or not re.fullmatch("[a-f0-9]{64}", meta["sha256"])
    ):
        raise ValueError("Invalid history metadata")
    version = meta.get("schema_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError("Unsupported history schema")
    digest = sha256(calendar).hexdigest() if calendar is not None else None
    if version == 2:
        if (
            fmt not in SESSION_ARCHIVES
            or calendar is None
            or meta.get("calendar_sha256") != digest
            or meta.get("availability") != "assumed_at_bar_close"
            or meta.get("adjustment") != "raw"
            or meta.get("kind") not in ("ETF", "EQUITY", "INDEX")
        ):
            raise ValueError("Invalid session calendar or price policy")
    elif calendar is not None or "calendar_sha256" in meta:
        raise ValueError("A calendar requires history schema 2")
    daily = fmt in ("pattern-daily", "pattern-spot-daily")
    if fmt in ("pattern-hourly", "pattern-spot-daily"):
        if not re.fullmatch(r"[A-Z0-9]+/[A-Z0-9]+", symbol) or len(set(symbol.split("/"))) != 2:
            raise ValueError("Invalid spot pair")
    elif "/" in symbol:
        raise ValueError("Invalid equity symbol")
    expected = _expected_bars(calendar, symbol, daily) if calendar is not None else None
    eastern = ZoneInfo("America/New_York") if fmt == "pattern-minute" else None
    samples: list[Sample] = []
    now = datetime.now(UTC)
    for index, row in enumerate(csv.reader(StringIO(rows), strict=True)):
        if len(row) != 8 or index >= 250000 or row[7] not in ("0", "1"):
            raise ValueError("Invalid observation")
        start, end = (datetime.fromtimestamp(int(v), UTC) for v in row[:2])
        previous = samples[-1].bar.closed_at if samples else None
        if end > now or end <= start or (previous and start < previous):
            raise ValueError("Expected ordered closed observations")
        reset = row[7] == "1"
        slot = 0 if daily else start.hour
        opening, closing = False, daily
        if expected is not None:
            bounds = next(expected, None)
            if bounds is None or bounds[:2] != (start, end):
                raise ValueError("Observation does not match the declared market calendar")
            opening, closing, action = bounds[2:]
            reset = reset or action
            if eastern:
                local = start.astimezone(eastern)
                slot = local.hour * 60 + local.minute - 570
        elif eastern:
            local = start.astimezone(eastern)
            slot = local.hour * 60 + local.minute - 570
            if (
                start.second
                or end - start != timedelta(minutes=1)
                or local.weekday() > 4
                or not 0 <= slot < 390
                or "/" in symbol
            ):
                raise ValueError("Invalid regular session minute")
            opening, closing = slot == 0, slot == 389
            if previous and previous != start:
                reset = reset or not (
                    opening and samples[-1].session_end and (start - previous).days <= 4
                )
        elif fmt == "pattern-spot-daily":
            if start.time() != datetime.min.time() or end - start != timedelta(days=1):
                raise ValueError("Invalid UTC trading day")
            reset = reset or bool(previous and start != previous)
        elif daily:
            if (
                start.date() != end.date()
                or start.weekday() > 4
                or (previous and previous.date() == start.date())
            ):
                raise ValueError("Invalid daily session")
            reset = reset or bool(previous and (start.date() - previous.date()).days > 4)
        else:
            if start.minute or start.second or end - start != timedelta(hours=1):
                raise ValueError("Invalid hourly interval")
            reset = reset or bool(previous and start != previous)
        candle = Candle(start, end, *map(Decimal, row[2:7]))
        if fmt in ("pattern-hourly", "pattern-spot-daily") and candle.volume <= 0:
            raise ValueError("Missing spot volume")
        samples.append(Sample(candle, slot, opening, reset, closing))
    if expected is not None and next(expected, None) is not None:
        raise ValueError("Missing observations at the end of the declared market calendar")
    if len(samples) < 2:
        raise ValueError("Empty history")
    return PatternHistory(symbol, fmt, meta["sha256"], samples, digest)
