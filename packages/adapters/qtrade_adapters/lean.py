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
