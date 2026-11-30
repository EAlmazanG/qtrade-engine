from collections import deque
from decimal import Decimal


class RollingMean:
    def __init__(self, period: int) -> None:
        if period < 1:
            raise ValueError("A rolling mean requires a positive period")
        self.period = period
        self._values: deque[Decimal] = deque()
        self._total = Decimal(0)

    def update(self, value: Decimal) -> Decimal | None:
        if len(self._values) == self.period:
            self._total -= self._values.popleft()
        self._values.append(value)
        self._total += value
        if len(self._values) < self.period:
            return None
        return self._total / self.period

    def scale(self, factor: Decimal) -> None:
        self._values = deque(value * factor for value in self._values)
        self._total = sum(self._values, Decimal(0))
