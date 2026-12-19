import csv
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from qtrade_engine.backtest import Candle

from qtrade_adapters.equities import MARKET_ZONE, MINUTE, Observation, Session


def parse_minute_trades(raw: bytes, symbol: str, session: Session) -> tuple[Observation, ...]:
    duration = session.closes_at - session.opens_at
    if duration > timedelta(hours=8):
        raise ValueError("A regular session must fit within eight hours")
    midnight = datetime.combine(session.day, time(), tzinfo=MARKET_ZONE)
    observations: list[Observation] = []
    previous = -1
    for index, row in enumerate(csv.reader(raw.decode().splitlines(), strict=True), start=1):
        try:
            if len(row) != 6:
                raise ValueError("Expected milliseconds, four prices and volume")
            milliseconds, opening, high, low, closing, volume = map(int, row)
            if not previous < milliseconds < 86_400_000 or milliseconds % 60_000:
                raise ValueError("Expected an ordered, minute-aligned time within the market date")
            previous = milliseconds
            opened = (midnight + timedelta(milliseconds=milliseconds)).astimezone(UTC)
            closed = opened + MINUTE
            if session.opens_at <= opened and closed <= session.closes_at:
                candle = Candle(
                    opened,
                    closed,
                    Decimal(f"{opening}e-4"),
                    Decimal(f"{high}e-4"),
                    Decimal(f"{low}e-4"),
                    Decimal(f"{closing}e-4"),
                    Decimal(volume),
                )
                observations.append(Observation(symbol, candle, None))
        except ValueError as error:
            raise ValueError(f"Invalid LEAN minute trade at row {index}: {error}") from error
    if len(observations) != duration // MINUTE or any(
        row.candle.opened_at != session.opens_at + index * MINUTE
        for index, row in enumerate(observations)
    ):
        raise ValueError("LEAN history requires every minute of the supplied regular session")
    return tuple(observations)


def parse_minute_quote_openings(
    raw: bytes, session: Session
) -> dict[datetime, tuple[Decimal, Decimal]]:
    midnight = datetime.combine(session.day, time(), tzinfo=MARKET_ZONE)
    quotes = {}
    previous = -1
    for index, row in enumerate(csv.reader(raw.decode().splitlines(), strict=True), start=1):
        try:
            if len(row) != 11:
                raise ValueError("Expected milliseconds, bid and ask OHLC, and quote sizes")
            milliseconds = int(row[0])
            if not previous < milliseconds < 86_400_000 or milliseconds % 60_000:
                raise ValueError("Expected an ordered, minute-aligned time within the market date")
            previous = milliseconds
            stamp = (midnight + timedelta(milliseconds=milliseconds)).astimezone(UTC)
            if session.opens_at <= stamp < session.closes_at:
                bid, ask = int(row[1]), int(row[6])
                if min(bid, ask) < 0:
                    raise ValueError("Opening quotes cannot be negative")
                quotes[stamp] = (Decimal(f"{bid}e-4"), Decimal(f"{ask}e-4"))
        except ValueError as error:
            raise ValueError(f"Invalid LEAN minute quote at row {index}: {error}") from error
    return quotes


def parse_daily_trades(raw: bytes, sessions: list[Session]) -> tuple[Candle, ...]:
    expected = {session.day: session for session in sessions}
    candles = []
    previous = None
    for index, row in enumerate(csv.reader(raw.decode().splitlines(), strict=True), start=1):
        try:
            if len(row) != 6:
                raise ValueError("Expected a date, four prices and volume")
            stamp = datetime.strptime(row[0], "%Y%m%d %H:%M")
            if stamp.strftime("%Y%m%d %H:%M") != row[0] or stamp.time() != time():
                raise ValueError("Expected the market date at midnight")
            day = stamp.date()
            if previous is not None and day <= previous:
                raise ValueError("Market dates must be unique and chronological")
            previous = day
            if not sessions[0].day <= day <= sessions[-1].day:
                continue
            session = expected.get(day)
            if session is None:
                raise ValueError("Unexpected trade date inside the declared market calendar")
            opening, high, low, closing, volume = map(int, row[1:])
            if volume <= 0:
                raise ValueError("An execution reference requires positive volume")
            candles.append(
                Candle(
                    session.opens_at,
                    session.closes_at,
                    Decimal(f"{opening}e-4"),
                    Decimal(f"{high}e-4"),
                    Decimal(f"{low}e-4"),
                    Decimal(f"{closing}e-4"),
                    Decimal(volume),
                )
            )
        except ValueError as error:
            raise ValueError(f"Invalid LEAN daily trade at row {index}: {error}") from error
    if len(candles) != len(sessions):
        raise ValueError("LEAN history must contain every declared market session")
    return tuple(candles)
