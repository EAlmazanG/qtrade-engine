from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Context, Decimal, localcontext

from qtrade_engine.backtest import Candle
from qtrade_engine.indicators import ExponentialMean, RollingMean, WilderRSI
from qtrade_engine.patterns import CandlePatterns
from qtrade_engine.structure import MarketStructure, Structure

VERSION = 1
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Reading:
    candle: Candle
    sma: dict[int, Decimal | None]
    ema: dict[int, Decimal | None]
    rsi: dict[int, Decimal | None]
    patterns: tuple[str, ...]
    structure: Structure | None

    @property
    def available_at(self) -> datetime:
        return self.candle.closed_at


class Technicals:
    def __init__(
        self,
        *,
        sma: tuple[int, ...] = (),
        ema: tuple[int, ...] = (),
        rsi: tuple[int, ...] = (),
        patterns: bool = True,
        structure: MarketStructure | None = None,
    ) -> None:
        self._sma = {n: RollingMean(n) for n in sma}
        self._ema = {n: ExponentialMean(n) for n in ema}
        self._rsi = {n: WilderRSI(n) for n in rsi}
        self._patterns = CandlePatterns() if patterns else None
        self._structure = structure
        self._last: datetime | None = None

    def update(self, candle: Candle) -> Reading:
        if self._last is not None and candle.opened_at < self._last:
            raise ValueError("Expected chronological, non-overlapping candles")
        self._last = candle.closed_at
        with localcontext(Context(prec=34)):
            return Reading(
                candle,
                {n: mean.update(candle.closing) for n, mean in self._sma.items()},
                {n: mean.update(candle.closing) for n, mean in self._ema.items()},
                {n: indicator.update(candle.closing) for n, indicator in self._rsi.items()},
                self._patterns.update(candle) if self._patterns else (),
                self._structure.update(candle) if self._structure else None,
            )


class _Bucket:
    def __init__(self, duration: timedelta, factory: Callable[[], Technicals]) -> None:
        self.duration = duration
        self.tools = factory()
        self.first: Candle | None = None
        self.end = EPOCH
        self.high = self.low = self.volume = Decimal(0)

    def push(self, bar: Candle, anchor: datetime) -> Reading | None:
        if self.first is None:
            if (bar.opened_at - anchor) % self.duration:
                return None
            self.first = bar
            self.end = bar.opened_at + self.duration
            self.high, self.low, self.volume = bar.high, bar.low, bar.volume
        else:
            self.high = max(self.high, bar.high)
            self.low = min(self.low, bar.low)
            self.volume += bar.volume
        if bar.closed_at < self.end:
            return None
        first, self.first = self.first, None
        complete = (
            bar
            if first is bar
            else Candle(
                first.opened_at,
                bar.closed_at,
                first.opening,
                self.high,
                self.low,
                bar.closing,
                self.volume,
            )
        )
        return self.tools.update(complete)


class MultiTimeframe:
    def __init__(
        self,
        base: timedelta,
        frames: dict[timedelta, Callable[[], Technicals]],
        *,
        anchor: datetime = EPOCH,
    ) -> None:
        if base <= timedelta(0) or not frames or anchor.utcoffset() is None:
            raise ValueError("Require a positive base, frames and an aware anchor")
        if any(size < base or size % base for size in frames):
            raise ValueError("Each duration must be a positive multiple of the base")
        self._base = base
        self._frames = frames.copy()
        self._anchor = anchor.astimezone(UTC)
        self.reset()

    def reset(self) -> None:
        self._last: datetime | None = None
        self._buckets = [_Bucket(size, factory) for size, factory in self._frames.items()]
        if len({id(bucket.tools) for bucket in self._buckets}) != len(self._buckets):
            raise ValueError("Use independent tools for each timeframe")
        self._latest: dict[timedelta, Reading] = {}

    def latest(self, duration: timedelta) -> Reading | None:
        return self._latest.get(duration)

    def update(self, bar: Candle) -> dict[timedelta, Reading]:
        if bar.opened_at.utcoffset() or bar.closed_at.utcoffset():
            raise ValueError("Convert fixed-duration candles to UTC first")
        if (
            bar.closed_at - bar.opened_at != self._base
            or (bar.opened_at - self._anchor) % self._base
        ):
            raise ValueError("Candle does not match the base grid")
        if self._last is not None:
            if bar.opened_at < self._last:
                raise ValueError("Duplicate or overlapping candle")
            if bar.opened_at != self._last:
                self.reset()
        self._last = bar.closed_at
        updates = {}
        with localcontext(Context(prec=34)):
            for bucket in self._buckets:
                reading = bucket.push(bar, self._anchor)
                if reading is not None:
                    updates[bucket.duration] = reading
        self._latest.update(updates)
        return updates

    def stream(self, bars: Iterable[Candle]) -> Iterator[dict[timedelta, Reading]]:
        for bar in bars:
            yield self.update(bar)
