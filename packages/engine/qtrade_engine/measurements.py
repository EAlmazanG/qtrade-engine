from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from statistics import median

from qtrade_engine.backtest import Candle
from qtrade_engine.indicators import ExponentialMean, RollingMean


class Wilder:
    def __init__(self) -> None:
        self.seed = RollingMean(14)
        self.value: Decimal | None = None

    def update(self, x: Decimal) -> Decimal | None:
        if self.value is None:
            self.value = self.seed.update(x)
        else:
            self.value += (x - self.value) / 14
        return self.value


@dataclass(frozen=True, slots=True)
class Measures:
    atr: Decimal | None
    atr_pct: Decimal | None
    plus_di: Decimal | None
    minus_di: Decimal | None
    adx: Decimal | None
    macd: Decimal | None
    signal: Decimal | None
    histogram: Decimal | None
    ppo: Decimal | None
    ppo_signal: Decimal | None
    upper: Decimal | None
    lower: Decimal | None
    width: Decimal | None
    percentile_b: Decimal | None
    efficiency: Decimal | None
    change: Decimal | None
    channel_high: Decimal | None
    channel_low: Decimal | None
    vwap: Decimal | None
    relative_volume: Decimal | None


class Measurements:
    def __init__(self) -> None:
        self.fast, self.slow = ExponentialMean(12), ExponentialMean(26)
        self.signal, self.ppo_signal = ExponentialMean(9), ExponentialMean(9)
        self.atr, self.plus, self.minus, self.adx = Wilder(), Wilder(), Wilder(), Wilder()
        self.history: deque[Candle] = deque(maxlen=20)
        self.turnover = self.volume = Decimal(0)
        self.volumes: dict[int, deque[Decimal]] = {}

    def update(self, bar: Candle, slot: int | None = None) -> Measures:
        close = bar.closing
        fast, slow = self.fast.update(close), self.slow.update(close)
        macd = signal = ppo = ppo_signal = hist = None
        if fast is not None and slow is not None:
            macd = fast - slow
            signal = self.signal.update(macd)
            ppo = 100 * macd / slow
            ppo_signal = self.ppo_signal.update(ppo)
            if signal is not None:
                hist = macd - signal
        atr = plus = minus = adx = None
        if self.history:
            last = self.history[-1]
            atr = self.atr.update(max(bar.high, last.closing) - min(bar.low, last.closing))
            up, down = bar.high - last.high, last.low - bar.low
            pos = self.plus.update(up if up > max(Decimal(0), down) else Decimal(0))
            neg = self.minus.update(down if down > max(Decimal(0), up) else Decimal(0))
            if atr and pos is not None and neg is not None:
                plus, minus = 100 * pos / atr, 100 * neg / atr
                if plus + minus:
                    adx = self.adx.update(100 * abs(plus - minus) / (plus + minus))
        high = low = change = efficiency = None
        if len(self.history) == 20:
            high = max(x.high for x in self.history)
            low = min(x.low for x in self.history)
            prices = [x.closing for x in self.history] + [close]
            travel = sum(
                (abs(y - x) for x, y in zip(prices[:-1], prices[1:], strict=True)), Decimal(0)
            )
            change = close / prices[0] - 1
            if travel:
                efficiency = abs(close - prices[0]) / travel
        self.history.append(bar)
        upper = lower = width = percent = None
        if len(self.history) == 20:
            mean = sum((x.closing for x in self.history), Decimal(0)) / 20
            radius = (
                2 * (sum(((x.closing - mean) ** 2 for x in self.history), Decimal(0)) / 20).sqrt()
            )
            upper, lower = mean + radius, mean - radius
            width = 2 * radius / mean
            if radius:
                percent = (close - lower) / (2 * radius)
        vwap = relative = None
        if slot is not None:
            if slot == 0:
                self.volume = self.turnover = Decimal(0)
            self.turnover += bar.volume * (bar.high + bar.low + close) / 3
            self.volume += bar.volume
            if self.volume:
                vwap = self.turnover / self.volume
            previous = self.volumes.setdefault(slot, deque(maxlen=20))
            if len(previous) == 20 and (typical := median(previous)):
                relative = bar.volume / typical
            previous.append(bar.volume)
        return Measures(
            atr,
            100 * atr / close if atr is not None else None,
            plus,
            minus,
            adx,
            macd,
            signal,
            hist,
            ppo,
            ppo_signal,
            upper,
            lower,
            width,
            percent,
            efficiency,
            change,
            high,
            low,
            vwap,
            relative,
        )
