from collections import deque

from qtrade_engine.backtest import Candle


class CandlePatterns:
    def __init__(self) -> None:
        self._previous: deque[Candle] = deque(maxlen=2)

    def update(self, candle: Candle) -> tuple[str, ...]:
        found = []
        opening, closing = candle.opening, candle.closing
        body = abs(closing - opening)
        span = candle.high - candle.low
        upper = candle.high - max(opening, closing)
        lower = min(opening, closing) - candle.low
        if body * 10 <= span:
            found.append("doji")
        elif lower >= 2 * body and upper * 2 <= body:
            found.append("hammer_shape")
        elif upper >= 2 * body and lower * 2 <= body:
            found.append("inverted_hammer_shape")
        elif body * 10 >= span * 9:
            found.append("bullish_marubozu" if closing > opening else "bearish_marubozu")

        if self._previous:
            last = self._previous[-1]
            if candle.high < last.high and candle.low > last.low:
                found.append("inside_bar")
            if candle.high > last.high and candle.low < last.low:
                found.append("outside_bar")
            if body > abs(last.closing - last.opening):
                if opening <= last.closing < last.opening <= closing:
                    found.append("bullish_engulfing")
                if closing <= last.opening < last.closing <= opening:
                    found.append("bearish_engulfing")

        if len(self._previous) == 2:
            first, middle = self._previous
            if (
                first.opening < first.closing < middle.closing < closing
                and first.opening <= middle.opening <= first.closing
                and middle.opening <= opening <= middle.closing
            ):
                found.append("three_white_soldiers")
            if (
                first.opening > first.closing > middle.closing > closing
                and first.opening >= middle.opening >= first.closing
                and middle.opening >= opening >= middle.closing
            ):
                found.append("three_black_crows")

        self._previous.append(candle)
        return tuple(found)
