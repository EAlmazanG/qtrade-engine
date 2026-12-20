from collections.abc import Sequence
from decimal import Decimal

from qtrade_engine.backtest import Candle

SHAPES = (
    "doji hammer_shape inverted_hammer_shape bullish_marubozu bearish_marubozu "
    "inside_bar outside_bar bullish_engulfing bearish_engulfing three_white_soldiers "
    "three_black_crows pin_bar shooting_star hanging_man spinning_top dragonfly_doji "
    "gravestone_doji bullish_harami bearish_harami piercing_line dark_cloud_cover "
    "tweezer_top tweezer_bottom bullish_kicker bearish_kicker three_inside_up "
    "three_inside_down morning_star evening_star rising_three_methods falling_three_methods"
).split()


def _body(bar: Candle) -> Decimal:
    return bar.closing - bar.opening


def _inside(first: Candle, second: Candle) -> bool:
    return first.low < second.low and second.high < first.high


def _harami(a: Candle, b: Candle) -> bool:
    return (
        _body(a) * _body(b) < 0
        and min(a.opening, a.closing) < min(b.opening, b.closing)
        and max(a.opening, a.closing) > max(b.opening, b.closing)
    )


def formations(bars: Sequence[Candle], atr: Decimal) -> set[str]:
    """Classify a trailing window of at least six bars using prior volatility."""
    a, b, c = bars[-3:]
    span = c.high - c.low
    size = abs(_body(c))
    upper = c.high - max(c.opening, c.closing)
    lower = min(c.opening, c.closing) - c.low
    found: set[str] = set()
    if not span:
        return found
    if 10 * size <= span:
        if lower * 10 >= 8 * span:
            found.add("dragonfly_doji")
        if upper * 10 >= 8 * span:
            found.add("gravestone_doji")
    elif max(upper, lower) * 3 >= 2 * span and min(upper, lower) * 10 <= span:
        found.add("pin_bar")
        if b.closing > bars[-6].closing:
            found.add("shooting_star" if upper > lower else "hanging_man")
    elif size * 3 <= span and min(upper, lower) >= size:
        found.add("spinning_top")

    if _harami(b, c):
        found.add("bullish_harami" if _body(c) > 0 else "bearish_harami")
    if _harami(a, b):
        if _body(a) < 0 and c.closing > a.opening:
            found.add("three_inside_up")
        if _body(a) > 0 and c.closing < a.opening:
            found.add("three_inside_down")
    if _body(b) * _body(c) < 0:
        mid = (b.opening + b.closing) / 2
        if c.opening < b.low and mid < c.closing < b.opening:
            found.add("piercing_line")
        if c.opening > b.high and b.opening < c.closing < mid:
            found.add("dark_cloud_cover")
        if _body(c) < 0 and abs(c.high - b.high) <= atr / 20:
            found.add("tweezer_top")
        if _body(c) > 0 and abs(c.low - b.low) <= atr / 20:
            found.add("tweezer_bottom")
        if 10 * size >= 9 * span and 10 * abs(_body(b)) >= 9 * (b.high - b.low):
            if c.opening > b.opening and _body(c) > 0:
                found.add("bullish_kicker")
            if c.opening < b.opening and _body(c) < 0:
                found.add("bearish_kicker")
    if abs(_body(a)) >= atr and 3 * abs(_body(b)) <= abs(_body(a)):
        mid = (a.opening + a.closing) / 2
        if _body(a) < 0 < _body(c) and c.closing > mid and max(b.opening, b.closing) < mid:
            found.add("morning_star")
        if _body(a) > 0 > _body(c) and c.closing < mid and min(b.opening, b.closing) > mid:
            found.add("evening_star")
    first = bars[-5]
    middle = bars[-4:-1]
    if abs(_body(first)) >= atr and all(_inside(first, x) for x in middle):
        if _body(first) > 0 and all(_body(x) < 0 for x in middle) and c.closing > first.high:
            found.add("rising_three_methods")
        if _body(first) < 0 and all(_body(x) > 0 for x in middle) and c.closing < first.low:
            found.add("falling_three_methods")
    return found
