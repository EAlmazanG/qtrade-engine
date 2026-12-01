import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlencode
from urllib.request import urlopen

from qtrade_adapters.kraken import INSTRUMENTS, PAIR_KEYS, load_hourly
from qtrade_engine.backtest import Candle

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class Snapshot:
    closed: Candle
    open_time: datetime
    opening: Decimal
    latest: Decimal
    observed_at: datetime
    history: tuple[Candle, ...] = ()


def decode_snapshot(raw: bytes, instrument: str, observed_at: datetime) -> Snapshot:
    candles = load_hourly(raw, instrument, "kraken-ohlc-rest").candles
    result = json.loads(raw, parse_float=Decimal)["result"]
    symbol = next(name for name in PAIR_KEYS[instrument] if name in result)
    current = result[symbol][-1]
    opening_time = datetime.fromtimestamp(current[0], UTC)
    closed = candles[-1]
    if opening_time != closed.closed_at or not opening_time <= observed_at < opening_time + HOUR:
        raise ValueError("The feed does not cover the current UTC hour")
    return Snapshot(
        closed, opening_time, Decimal(current[1]), Decimal(current[4]), observed_at, candles
    )


def latest_hour(instrument: str, closed_bars: int = 2) -> Snapshot:
    query = urlencode(
        {
            "pair": INSTRUMENTS[instrument].symbol,
            "interval": 60,
            "since": int((datetime.now(UTC) - (closed_bars + 1) * HOUR).timestamp()),
        }
    )
    with urlopen(f"https://api.kraken.com/0/public/OHLC?{query}", timeout=10) as response:
        raw = response.read(200_000)
    snapshot = decode_snapshot(raw, instrument, datetime.now(UTC))
    return replace(snapshot, history=snapshot.history[-closed_bars:])


class HourlyFeed:
    def __init__(self, instrument: str, closed_bars: int) -> None:
        self.instrument = instrument
        self.closed_bars = closed_bars
        self._cached: Snapshot | None = None

    def sample(self, now: datetime) -> Snapshot:
        cached = self._cached
        if cached is not None and cached.open_time <= now < cached.open_time + HOUR:
            quote = latest_hour(self.instrument)
            if (
                quote.open_time == cached.open_time
                and len(quote.history) == 2
                and quote.history == cached.history[-2:]
            ):
                return replace(quote, history=cached.history)
        snapshot = latest_hour(self.instrument, self.closed_bars)
        if self.closed_bars > 2 and len(snapshot.history) == self.closed_bars:
            self._cached = snapshot
        else:
            self._cached = None
        return snapshot
