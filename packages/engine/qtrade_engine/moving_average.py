from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from qtrade_engine.backtest import Candle, Position
from qtrade_engine.indicators import RollingMean

MAX_AVERAGE_PERIOD = 10_000


@dataclass(frozen=True)
class MovingAverage:
    identifier: ClassVar[str] = "moving-average"
    version: ClassVar[int] = 1
    fast_period: int
    slow_period: int

    def __post_init__(self) -> None:
        if not 1 <= self.fast_period < self.slow_period <= MAX_AVERAGE_PERIOD:
            raise ValueError("Require a positive fast period below the slow period")

    def start(self) -> MovingAverageStrategy:
        return MovingAverageStrategy(self)


class MovingAverageStrategy:
    identifier: ClassVar[str] = MovingAverage.identifier
    version: ClassVar[int] = MovingAverage.version

    def __init__(self, parameters: MovingAverage) -> None:
        self._fast = RollingMean(parameters.fast_period)
        self._slow = RollingMean(parameters.slow_period)

    def target_position(self, candle: Candle) -> Position:
        return self.target_close(candle.closing)

    def target_close(self, price: Decimal) -> Position:
        fast = self._fast.update(price)
        slow = self._slow.update(price)
        return 1 if fast is not None and slow is not None and fast > slow else 0

    def on_split(self, new_shares: int, old_shares: int) -> None:
        factor = Decimal(old_shares) / new_shares
        self._fast.scale(factor)
        self._slow.scale(factor)
