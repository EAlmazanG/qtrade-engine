from collections import deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

from qtrade_engine.backtest import Candle
from qtrade_engine.indicators import check_period

Side = Literal["support", "resistance"]


@dataclass(frozen=True, slots=True)
class Pivot:
    side: Side
    index: int
    price: Decimal
    occurred_at: datetime
    available_at: datetime


@dataclass(frozen=True, slots=True)
class Level:
    side: Side
    price: Decimal
    touches: int
    available_at: datetime


@dataclass(frozen=True, slots=True)
class TrendLine:
    start: Pivot
    end: Pivot

    @property
    def available_at(self) -> datetime:
        return self.end.available_at

    @property
    def slope(self) -> Decimal:
        return (self.end.price - self.start.price) / (self.end.index - self.start.index)

    def price_at(self, index: int) -> Decimal:
        return self.end.price + self.slope * (index - self.end.index)


@dataclass(frozen=True, slots=True)
class Structure:
    index: int
    confirmed: tuple[Pivot, ...]
    levels: tuple[Level, ...]
    lines: tuple[TrendLine, ...]


def _broken(side: Side, price: Decimal, close: Decimal) -> bool:
    return close < price if side == "support" else close > price


class MarketStructure:
    def __init__(
        self, left: int = 2, right: int = 2, tolerance_bps: int = 25, pivot_limit: int = 32
    ) -> None:
        for period in (left, right, pivot_limit):
            check_period(period)
        if pivot_limit < 2 or type(tolerance_bps) is not int or not 0 <= tolerance_bps < 10000:
            raise ValueError("Require at least two pivots and tolerance in [0, 10000) bps")
        self._limit = pivot_limit
        self._left = left
        self._right = right
        self._bars: deque[Candle] = deque(maxlen=left + right + 1)
        self._index = -1
        self._tolerance = tolerance_bps
        self._pivots: dict[Side, deque[Pivot]] = {
            "support": deque(maxlen=pivot_limit),
            "resistance": deque(maxlen=pivot_limit),
        }
        self._levels: dict[Side, list[Level]] = {"support": [], "resistance": []}
        self._lines: dict[Side, TrendLine] = {}
        self._previous: dict[Side, Pivot] = {}

    def _confirm(self, side: Side, price: Decimal) -> Pivot:
        pivot = Pivot(
            side,
            self._index - self._right,
            price,
            self._bars[self._left].closed_at,
            self._bars[-1].closed_at,
        )
        points = self._pivots[side]
        if side in self._previous:
            self._lines[side] = TrendLine(self._previous[side], pivot)
        self._previous[side] = pivot
        points.append(pivot)
        nearby = [p for p in points if abs(p.price - price) * 10000 <= price * self._tolerance]
        if len(nearby) >= 2:
            levels = self._levels[side]
            levels[:] = [
                level
                for level in levels
                if abs(level.price - price) * 10000 > price * self._tolerance
            ]
            levels.append(
                Level(
                    side,
                    sum((p.price for p in nearby), Decimal(0)) / len(nearby),
                    len(nearby),
                    pivot.available_at,
                )
            )
            del levels[: -self._limit]
        return pivot

    def update(self, candle: Candle) -> Structure:
        self._index += 1
        self._bars.append(candle)
        confirmed = []
        if len(self._bars) == self._bars.maxlen:
            candidate = self._bars[self._left]
            if all(
                bar.high < candidate.high for i, bar in enumerate(self._bars) if i != self._left
            ):
                confirmed.append(self._confirm("resistance", candidate.high))
            if all(bar.low > candidate.low for i, bar in enumerate(self._bars) if i != self._left):
                confirmed.append(self._confirm("support", candidate.low))

        for side, line in tuple(self._lines.items()):
            if _broken(side, line.price_at(self._index), candle.closing):
                del self._lines[side]
        for side, points in self._pivots.items():
            if any(_broken(side, p.price, candle.closing) for p in points):
                self._pivots[side] = deque(
                    (p for p in points if not _broken(side, p.price, candle.closing)),
                    maxlen=self._limit,
                )
        for side, levels in self._levels.items():
            if levels:
                levels[:] = [
                    level for level in levels if not _broken(side, level.price, candle.closing)
                ]
        return Structure(
            self._index,
            tuple(confirmed),
            tuple(self._levels["support"] + self._levels["resistance"]),
            tuple(self._lines.values()),
        )
