from collections import deque
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext

from qtrade_engine.backtest import Candle
from qtrade_engine.formations import SHAPES, formations
from qtrade_engine.measurements import Measurements, Measures
from qtrade_engine.structure import MarketStructure, Pivot
from qtrade_engine.technicals import Reading, Technicals

EVENTS = tuple(
    SHAPES
    + (
        "rsi_recovery rsi_rollover macd_up macd_down ppo_up ppo_down ema_up ema_down "
        "channel_up channel_down band_reentry_low band_reentry_high high_volume "
        "vwap_up vwap_down strong_trend range_start compression release_up release_down "
        "higher_high lower_high higher_low lower_low rising_structure falling_structure "
        "bullish_divergence bearish_divergence hidden_bullish hidden_bearish "
        "double_top double_bottom support_rejection resistance_rejection "
        "break_up break_down failed_up failed_down retest_up retest_down "
        "support_line_touch resistance_line_touch opening_range_up opening_range_down "
        "gap_up gap_down trend_change_up trend_change_down"
    ).split()
)


@dataclass(frozen=True, slots=True)
class Observation:
    reading: Reading
    measures: Measures
    events: frozenset[str]
    regime: str


@dataclass(frozen=True, slots=True)
class Setup:
    name: str
    direction: int
    index: int
    threshold: Decimal
    cancel: Decimal


class PatternScanner:
    def __init__(self) -> None:
        self.tools = Technicals(ema=(20, 50), rsi=(14,), structure=MarketStructure())
        self.measures = Measurements()
        self.previous: Observation | None = None
        self.bars: deque[Candle] = deque(maxlen=6)
        self.widths: deque[Decimal] = deque(maxlen=120)
        self.tight = 0
        self.pivots: dict[str, tuple[Pivot, Decimal | None]] = {}
        self.oscillator: deque[Decimal | None] = deque(maxlen=3)
        self.swings: dict[str, int] = {}
        self.pending: dict[str, Setup] = {}
        self.contacts: set[tuple[str, int]] = set()
        self.opening: list[Candle] = []

    def update(
        self,
        bar: Candle,
        *,
        slot: int | None = None,
        session_minutes: bool = False,
        session_open: bool = False,
    ) -> Observation:
        with localcontext(Context(prec=34)):
            reading = self.tools.update(bar)
            m = self.measures.update(bar, slot)
            self.bars.append(bar)
            self.oscillator.append(reading.rsi[14])
            events = set(reading.patterns) if bar.high > bar.low else set()
            prev = self.previous
            if prev:
                self._crosses(prev, reading, m, events, slot)
                atr = prev.measures.atr
                if atr:
                    events.update(formations(list(self.bars), atr))
                    self._structure(prev, reading, atr, events)
                    self._compression(m, reading, events)
                if session_open and bar.opening != prev.reading.candle.closing:
                    events.add(
                        "gap_up" if bar.opening > prev.reading.candle.closing else "gap_down"
                    )
                if session_minutes and slot is not None and slot >= 30 and len(self.opening) == 30:
                    if (
                        prev.reading.candle.closing
                        <= max(x.high for x in self.opening)
                        < bar.closing
                    ):
                        events.add("opening_range_up")
                    if (
                        prev.reading.candle.closing
                        >= min(x.low for x in self.opening)
                        > bar.closing
                    ):
                        events.add("opening_range_down")
            if session_minutes and slot is not None:
                if slot == 0:
                    self.opening.clear()
                if slot < 30:
                    self.opening.append(bar)
            if m.width is not None:
                self.widths.append(m.width)
            regime = "unknown"
            if m.efficiency is not None and m.change is not None:
                regime = (
                    "range"
                    if m.efficiency < Decimal("0.25")
                    else ("up" if m.change > 0 else "down")
                )
            self.previous = Observation(reading, m, frozenset(events), regime)
            return self.previous

    def _crosses(
        self, prev: Observation, r: Reading, m: Measures, events: set[str], slot: int | None
    ) -> None:
        p = prev.measures
        old, now = prev.reading.candle.closing, r.candle.closing

        def cross(
            up: str,
            down: str,
            a: Decimal | None,
            b: Decimal | None,
            c: Decimal | None,
            d: Decimal | None,
        ) -> None:
            if a is None or b is None or c is None or d is None:
                return
            if a <= b and c > d and up:
                events.add(up)
            if a >= b and c < d and down:
                events.add(down)

        cross("rsi_recovery", "", prev.reading.rsi[14], Decimal(30), r.rsi[14], Decimal(30))
        cross("", "rsi_rollover", prev.reading.rsi[14], Decimal(70), r.rsi[14], Decimal(70))
        cross("macd_up", "macd_down", p.macd, p.signal, m.macd, m.signal)
        cross("ppo_up", "ppo_down", p.ppo, p.ppo_signal, m.ppo, m.ppo_signal)
        cross(
            "ema_up", "ema_down", prev.reading.ema[20], prev.reading.ema[50], r.ema[20], r.ema[50]
        )
        if slot != 0:
            cross("vwap_up", "vwap_down", old, p.vwap, now, m.vwap)
        cross("band_reentry_low", "", old, p.lower, now, m.lower)
        cross("", "band_reentry_high", old, p.upper, now, m.upper)
        cross("strong_trend", "", p.adx, Decimal(25), m.adx, Decimal(25))
        cross("", "range_start", p.efficiency, Decimal("0.25"), m.efficiency, Decimal("0.25"))
        if m.relative_volume is not None and m.relative_volume > Decimal("1.5"):
            events.add("high_volume")
        if m.channel_high and now > m.channel_high:
            events.add("channel_up")
        if m.channel_low and now < m.channel_low:
            events.add("channel_down")

    def _compression(self, m: Measures, r: Reading, events: set[str]) -> None:
        if len(self.widths) < 120 or m.width is None:
            return
        self.tight = self.tight + 1 if m.width < sorted(self.widths)[11] else 0
        if self.tight == 3:
            events.add("compression")
            bars = list(self.bars)[-3:]
            assert r.structure
            self.pending["release"] = Setup(
                "release", 1, r.structure.index, max(x.high for x in bars), min(x.low for x in bars)
            )

    def _resolve(self, index: int, bar: Candle, events: set[str]) -> None:
        for key, s in list(self.pending.items()):
            age = index - s.index
            sign = s.direction
            suffix = "up" if sign == 1 else "down"
            if key == "release":
                if bar.closing > s.threshold or bar.closing < s.cancel:
                    events.add("release_up" if bar.closing > s.threshold else "release_down")
                elif age < 5:
                    continue
            elif s.name == "break":
                if sign * (bar.closing - s.cancel) < 0:
                    if age <= 5:
                        events.add("failed_" + suffix)
                elif (
                    sign * (bar.closing - s.threshold) > 0
                    and bar.low <= max(s.threshold, s.cancel)
                    and bar.high >= min(s.threshold, s.cancel)
                ):
                    events.add("retest_" + suffix)
                elif age < 10:
                    continue
            elif sign * (bar.closing - s.threshold) > 0:
                events.add(key)
            elif age < 20 and sign * (bar.closing - s.cancel) >= 0:
                continue
            del self.pending[key]

    def _structure(self, prev: Observation, r: Reading, atr: Decimal, events: set[str]) -> None:
        old, current = prev.reading.structure, r.structure
        assert old and current
        bar, index, b = r.candle, current.index, atr / 10
        self._resolve(index, bar, events)
        for level in old.levels:
            sign = 1 if level.side == "resistance" else -1
            suffix = "up" if sign == 1 else "down"
            price = level.price
            extreme = bar.high if sign == 1 else bar.low
            if sign * (bar.closing - price) > b:
                events.add("break_" + suffix)
                self.pending[suffix] = Setup(
                    "break", sign, index, price + sign * b, price - sign * b
                )
            elif sign * (extreme - price) > b and sign * (bar.closing - price) < -b:
                events.add(level.side + "_rejection")
        active = set()
        for line in old.lines:
            side = line.start.side
            key = (side, line.end.index)
            active.add(key)
            price = line.price_at(index)
            touch = bar.low if side == "support" else bar.high
            if (
                key not in self.contacts
                and abs(touch - price) <= b
                and (bar.closing > price if side == "support" else bar.closing < price)
            ):
                self.contacts.add(key)
                events.add(side + "_line_touch")
        self.contacts.intersection_update(active)
        for swing_side, (point, _) in self.pivots.items():
            sign = 1 if swing_side == "resistance" else -1
            if (
                self.swings.get(swing_side)
                == self.swings.get("support" if sign == 1 else "resistance")
                == -sign
            ):
                if (
                    sign * (prev.reading.candle.closing - point.price)
                    <= 0
                    < sign * (bar.closing - point.price)
                ):
                    events.add("trend_change_up" if sign == 1 else "trend_change_down")
        for pivot in current.confirmed:
            self._pivot(pivot, self.oscillator[0], atr, events)

    def _pivot(self, p: Pivot, rsi: Decimal | None, atr: Decimal, events: set[str]) -> None:
        side = p.side
        prior = self.pivots.get(side)
        self.pivots[side] = (p, rsi)
        if not prior:
            return
        a, old_rsi = prior
        diff = p.price - a.price
        low = side == "support"
        other = "resistance" if low else "support"
        sign = 1 if low else -1
        self.swings[side] = (diff > 0) - (diff < 0)
        if diff:
            events.add(("higher_" if diff > 0 else "lower_") + ("low" if low else "high"))
            if self.swings.get(other) == self.swings[side]:
                events.add("rising_structure" if diff > 0 else "falling_structure")
        if not 5 <= p.index - a.index <= 50:
            return
        b = atr / 10
        if abs(diff) > b and rsi is not None and old_rsi is not None and diff * (rsi - old_rsi) < 0:
            if diff * sign < 0:
                events.add("bullish_divergence" if low else "bearish_divergence")
            elif self.swings.get(other) == sign:
                events.add("hidden_bullish" if low else "hidden_bearish")
        if abs(diff) <= b and other in self.pivots:
            neck = self.pivots[other][0]
            if (
                a.index < neck.index < p.index
                and min(sign * (neck.price - x) for x in (a.price, p.price)) >= atr
            ):
                name = "double_bottom" if low else "double_top"
                stop = min(a.price, p.price) if low else max(a.price, p.price)
                self.pending[name] = Setup(
                    name, sign, p.index + 2, neck.price + sign * b, stop - sign * b
                )
