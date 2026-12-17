import json
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from qtrade_adapters.lean_forex import HOUR

MAX_CALENDAR_BYTES = 16 * 1024 * 1024
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY = timedelta(days=1)


def _offset(value: str) -> timedelta:
    if value == "1.00:00:00":
        return DAY
    parsed = time.fromisoformat(value)
    if parsed.tzinfo is not None:
        raise ValueError("Expected local session times")
    midnight = datetime.combine(date.min, time.min)
    return datetime.combine(date.min, parsed) - midnight


def _date(value: str) -> date:
    return datetime.strptime(value, "%m/%d/%Y").date()


def expected_forex_quote_hours(
    raw: bytes, pair: str, start: datetime, end: datetime
) -> tuple[str, set[datetime]]:
    if len(raw) > MAX_CALENDAR_BYTES:
        raise ValueError("The LEAN market hours database exceeds 16 MiB")
    entries = json.loads(raw)["entries"]
    key = f"Forex-oanda-{pair.replace('/', '')}"
    if key not in entries:
        key = "Forex-oanda-[*]"
    entry = entries[key]
    if entry["dataTimeZone"] != "UTC":
        raise ValueError("Expected the LEAN OANDA UTC data time zone")
    try:
        exchange_zone = ZoneInfo(entry["exchangeTimeZone"])
    except ZoneInfoNotFoundError as error:
        raise ValueError("Unrecognized LEAN exchange time zone") from error
    schedule = [
        [
            (_offset(row["start"]), _offset(row["end"]))
            for row in entry[day]
            if row["state"] == "market"
        ]
        for day in WEEKDAYS
    ]
    if any(
        not timedelta(0) <= start_offset < end_offset <= DAY
        for sessions in schedule
        for start_offset, end_offset in sessions
    ):
        raise ValueError("Invalid LEAN regular market hours")
    if not isinstance(entry["earlyCloses"], dict) or not isinstance(entry["lateOpens"], dict):
        raise ValueError("Expected date-keyed LEAN session overrides")
    holidays = {_date(value) for value in entry["holidays"]}
    early = {_date(key): _offset(value) for key, value in entry["earlyCloses"].items()}
    late = {_date(key): _offset(value) for key, value in entry["lateOpens"].items()}

    expected: set[datetime] = set()
    day = start.astimezone(exchange_zone).date()
    last_day = end.astimezone(exchange_zone).date()
    while day <= last_day:
        if day not in holidays:
            midnight = datetime.combine(day, time.min, tzinfo=exchange_zone)
            for start_offset, end_offset in schedule[day.weekday()]:
                local_open = midnight + max(start_offset, late.get(day, timedelta(0)))
                local_close = midnight + min(end_offset, early.get(day, DAY))
                if local_open >= local_close:
                    continue
                opened = local_open.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
                closed = min(end, local_close.astimezone(UTC))
                hour = max(start, opened)
                while hour < closed:
                    expected.add(hour)
                    hour += HOUR
        day += DAY
    return key, expected
