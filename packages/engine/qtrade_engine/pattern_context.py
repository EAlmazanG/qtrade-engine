from collections import deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, localcontext

from qtrade_engine.backtest import Candle
from qtrade_engine.scanner import EVENTS, Observation, PatternScanner

STATES = (
    "trend_up",
    "trend_down",
    "sideways",
    "ema_bull",
    "ema_bear",
    "rsi_above_50",
    "rsi_below_50",
    "adx_above_25",
)
MINUTES = {"base": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "1d": 390}
HOURS = {"base": 1, "2h": 2, "4h": 4, "6h": 6, "12h": 12, "1d": 24, "1w": 168}
DAILY = {"base": 1, "1w": 5, "1mo": 23}
SPOT_DAILY = {"base": 1, "1w": 7, "1mo": 31}
SESSION_EVENTS = {
    "opening_range_up",
    "opening_range_down",
    "gap_up",
    "gap_down",
    "vwap_up",
    "vwap_down",
}


def frames(source: str) -> dict[str, int]:
    if source == "pattern-spot-daily":
        return SPOT_DAILY
    if source in ("us-equity-daily", "pattern-daily"):
        return DAILY
    if source in ("us-equity-session", "us-equity-series", "pattern-minute"):
        return MINUTES
    return HOURS


@dataclass(frozen=True, slots=True)
class Condition:
    event: str
    frame: str = "base"
    window: int = 1
    lag: int = 0

    @property
    def key(self) -> str:
        if self.frame == "base" and self.window == 1 and not self.lag and self.event in EVENTS:
            return self.event
        return f"{self.event}@{self.frame}:{self.window}:{self.lag}"

    @classmethod
    def parse(cls, key: str) -> "Condition":
        if key in EVENTS:
            return cls(key)
        name, _, spec = key.partition("@")
        parts = spec.split(":")
        if (
            name not in (*EVENTS, *STATES)
            or len(parts) != 3
            or not all(x.isascii() and x.isdigit() and len(x) <= 2 for x in parts[1:])
        ):
            raise ValueError("Invalid event or context")
        condition = cls(name, parts[0], int(parts[1]), int(parts[2]))
        if (
            not 1 <= condition.window <= 50
            or condition.lag > 50
            or (name in STATES and condition.window != 1)
        ):
            raise ValueError("Invalid lookback or lag")
        return condition


def validate_conditions(
    keys: tuple[str, ...], source: str, *, require_trigger: bool = True
) -> tuple[Condition, ...]:
    sizes = frames(source)
    rules = tuple(Condition.parse(key) for key in keys)
    if not rules:
        return rules
    for rule in rules:
        if rule.frame not in sizes or (rule.frame != "base" and rule.event in SESSION_EVENTS):
            raise ValueError("Unsupported timeframe for this event or history")
    fastest = min(sizes[r.frame] for r in rules)
    if require_trigger and not any(
        sizes[r.frame] == fastest and r.event in EVENTS and r.window == 1 and r.lag == 0
        for r in rules
    ):
        raise ValueError("Choose a current event on the shortest timeframe")
    for a in rules:
        for b in rules:
            if (
                a is not b
                and a.event == b.event
                and a.frame == b.frame
                and max(a.lag, b.lag) < min(a.lag + a.window, b.lag + b.window)
            ):
                raise ValueError("Separate repeated event windows on the same timeframe")
    return rules


def _state(obs: Observation, name: str) -> bool | None:
    if name in ("trend_up", "trend_down", "sideways"):
        if obs.regime == "unknown":
            return None
        return obs.regime == {"trend_up": "up", "trend_down": "down", "sideways": "range"}[name]
    if name in ("ema_bull", "ema_bear"):
        fast, slow = obs.reading.ema[20], obs.reading.ema[50]
        if fast is None or slow is None:
            return None
        return fast > slow if name == "ema_bull" else fast < slow
    if name == "adx_above_25":
        return None if obs.measures.adx is None else obs.measures.adx > 25
    rsi = obs.reading.rsi[14]
    if rsi is None:
        return None
    return rsi > 50 if name == "rsi_above_50" else rsi < 50


def _aggregate(bars: list[Candle]) -> Candle:
    return Candle(
        bars[0].opened_at,
        bars[-1].closed_at,
        bars[0].opening,
        max(b.high for b in bars),
        min(b.low for b in bars),
        bars[-1].closing,
        sum((b.volume for b in bars), Decimal(0)),
    )


class ClosedFrame:
    def __init__(self, frame: str, source: str) -> None:
        self.frame = frame
        self.sizes = frames(source)
        self.size = self.sizes[frame]
        self.scanner = PatternScanner()
        self.pending: list[Candle] = []
        self.history: deque[Observation] = deque(maxlen=100)
        self.initial_period = True
        self.count = 0

    def _calendar(self, bar: Candle) -> Candle | None:
        completed = None
        if self.pending:
            a, b = self.pending[-1].opened_at, bar.opened_at
            changed = (
                a.isocalendar()[:2] != b.isocalendar()[:2]
                if self.frame == "1w"
                else (a.year, a.month) != (b.year, b.month)
            )
            if changed:
                if not self.initial_period:
                    completed = _aggregate(self.pending)
                self.initial_period = False
                self.pending.clear()
        self.pending.append(bar)
        return completed

    def update(self, bar: Candle, slot: int | None, session_end: bool) -> bool:
        if self.sizes is DAILY or self.sizes is SPOT_DAILY:
            complete = self._calendar(bar)
            if complete is None:
                return False
        else:
            if slot is None:
                raise ValueError("A session offset is required")
            if self.frame == "1w":
                slot += 24 * bar.opened_at.weekday()
            if slot % self.size == 0:
                self.pending.clear()
            if len(self.pending) != slot % self.size:
                self.pending.clear()
                return False
            self.pending.append(bar)
            if len(self.pending) != self.size and not (
                self.sizes is MINUTES and self.frame == "1d" and session_end
            ):
                return False
            complete = _aggregate(self.pending)
            self.pending.clear()
        volume_slot = 0
        if slot is not None and self.frame not in ("1w", "1d", "1mo"):
            volume_slot = slot // self.size
        self.history.append(self.scanner.update(complete, slot=volume_slot))
        self.count += 1
        return True


@dataclass(frozen=True, slots=True)
class ContextMatch:
    ready: bool
    names: frozenset[str]
    observed_at: tuple[tuple[str, datetime], ...] = ()
    tick: bool = True


class ContextScanner:
    """Evaluate trailing predicates only at closes of the shortest selected frame."""

    def __init__(self, source: str, keys: tuple[str, ...], *, require_trigger: bool = True) -> None:
        self.rules = validate_conditions(keys, source, require_trigger=require_trigger)
        if not self.rules:
            raise ValueError("Expected at least one condition")
        self.source = source
        self.sizes = frames(source)
        self.clock = min((r.frame for r in self.rules), key=self.sizes.__getitem__)
        self.last: datetime | None = None
        self.reset()

    def reset(self) -> None:
        self.higher = {
            f: ClosedFrame(f, self.source) for f in {r.frame for r in self.rules} if f != "base"
        }
        self.base: deque[Observation] = deque(maxlen=100)
        self.last = None
        self.count = 0

    def update(
        self, obs: Observation, slot: int | None = None, session_end: bool = False
    ) -> ContextMatch:
        bar = obs.reading.candle
        if self.last is not None:
            if bar.opened_at < self.last:
                raise ValueError("Expected increasing bars")
            if bar.opened_at != self.last and (
                self.sizes is HOURS or (self.sizes is MINUTES and slot != 0)
            ):
                self.reset()
        self.last = bar.closed_at
        self.base.append(obs)
        self.count += 1
        tick = self.clock == "base"
        with localcontext(Context(prec=34)):
            for frame, bucket in self.higher.items():
                if bucket.update(bar, slot, session_end) and frame == self.clock:
                    tick = True
        if not tick:
            return ContextMatch(False, frozenset(), tick=False)
        matched = []
        for rule in self.rules:
            bucket_for_rule = self.higher.get(rule.frame)
            history = bucket_for_rule.history if bucket_for_rule else self.base
            count = bucket_for_rule.count if bucket_for_rule else self.count
            # Reserve enough history for the selected indicator before treating absence as false.
            need = rule.window + rule.lag
            if len(history) < need or count < need - 1 + warmup(rule.event):
                return ContextMatch(False, frozenset())
            for offset in range(rule.lag, need):
                item = history[-1 - offset]
                if rule.event == "high_volume" and item.measures.relative_volume is None:
                    return ContextMatch(False, frozenset())
                hit = (
                    _state(item, rule.event) if rule.event in STATES else rule.event in item.events
                )
                if hit is None:
                    return ContextMatch(False, frozenset())
                if hit:
                    matched.append((rule.key, item.reading.available_at))
                    break
        return ContextMatch(True, frozenset(k for k, _ in matched), tuple(matched))


def warmup(name: str) -> int:
    if name in ("compression", "release_up", "release_down"):
        return 147
    if name in ("ema_up", "ema_down", "ema_bull", "ema_bear"):
        return 51
    if name.startswith(("macd_", "ppo_")):
        return 35
    if name in ("strong_trend", "adx_above_25"):
        return 29
    return 21
