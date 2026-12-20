from collections import deque
from decimal import Decimal


class RollingMean:
    def __init__(self, period: int) -> None:
        check_period(period)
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


def check_period(period: int) -> None:
    if type(period) is not int or period < 1:
        raise ValueError("Period must be a positive integer")


class ExponentialMean:
    def __init__(self, period: int) -> None:
        check_period(period)
        self.period = period
        self._count = 0
        self._value = Decimal(0)

    def update(self, value: Decimal) -> Decimal | None:
        if self._count < self.period:
            self._value += value
            self._count += 1
            if self._count < self.period:
                return None
            self._value /= self.period
        else:
            self._value += (value - self._value) * 2 / (self.period + 1)
        return self._value


class WilderRSI:
    def __init__(self, period: int = 14) -> None:
        check_period(period)
        self.period = period
        self._previous: Decimal | None = None
        self._gain = Decimal(0)
        self._loss = Decimal(0)
        self._count = 0

    def update(self, value: Decimal) -> Decimal | None:
        previous, self._previous = self._previous, value
        if previous is None:
            return None
        change = value - previous
        gain, loss = max(change, Decimal(0)), max(-change, Decimal(0))
        if self._count < self.period:
            self._gain += gain
            self._loss += loss
            self._count += 1
            if self._count < self.period:
                return None
            self._gain /= self.period
            self._loss /= self.period
        else:
            self._gain += (gain - self._gain) / self.period
            self._loss += (loss - self._loss) / self.period
        total = self._gain + self._loss
        return 100 * self._gain / total if total else Decimal(50)
