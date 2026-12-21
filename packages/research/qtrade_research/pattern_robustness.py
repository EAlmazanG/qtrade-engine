"""Chronological development checks using frozen discovery choices."""

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations
from math import comb
from statistics import median

from qtrade_engine.pattern_context import (
    SESSION_EVENTS,
    ClosedFrame,
    Condition,
    ContextScanner,
    frames,
)
from qtrade_engine.scanner import EVENTS

from qtrade_research.pattern_lab import (
    Event,
    Matches,
    Sample,
    compare,
    compare_joint,
    contrasts,
    detect,
    matching_limits,
    sign_probability,
)

Poll = Callable[[], None]


@dataclass(frozen=True)
class Plan:
    horizons: tuple[int, ...]
    all_frames: bool
    auto_pairs: bool
    stop: int
    target: int

    def clocks(self, source: str, names: tuple[str, ...]) -> tuple[str, ...]:
        if names:
            return (
                min(
                    (Condition.parse(n).frame for n in names),
                    key=frames(source).__getitem__,
                ),
            )
        return tuple(frames(source)) if self.all_frames else ("base",)

    def validate(self, source: str, names: tuple[str, ...], sizes: list[int]) -> None:
        if (
            not 1 <= len(self.horizons) <= 10
            or tuple(sorted(set(self.horizons))) != self.horizons
            or any(type(h) is not int or not 1 <= h <= 250 for h in self.horizons)
        ):
            raise ValueError("Choose 1–10 distinct increasing horizons from 1 to 250")
        if names and (self.all_frames or self.auto_pairs):
            raise ValueError("Automatic searches require an individual scan")
        if not (1 <= self.stop < 10000 and 1 <= self.target < 10000):
            raise ValueError("Invalid exit thresholds")
        units = len(self.clocks(source, names)) * len(self.horizons)
        if (
            not sizes
            or min(sizes) < 2
            or len(sizes) > 4
            or units * len(sizes) > 160
            or sum(sizes) * units * (4 if self.auto_pairs else 1) > 80000000
            or max(sizes) > 1000000
        ):
            raise ValueError("Reduce histories, frames or horizons")

    def family(
        self, source: str, names: tuple[str, ...], assets: int, studies: int
    ) -> int:
        choices = len(EVENTS) + (len(contrasts(names)) if names else 0)
        if self.auto_pairs:
            choices += 3 * comb(len(EVENTS), 2)
        return (
            choices
            * len(self.horizons)
            * len(self.clocks(source, names))
            * assets
            * studies
            * 2
            * 2
        )


def median_interval(values: list[float]) -> tuple[float, float] | None:
    """Distribution-free two-sided interval for the median block effect."""
    ordered = sorted(values)
    lo, hi = -1, len(values) // 2
    while lo + 1 < hi:
        k = (lo + hi) // 2
        if sign_probability(k, len(values)) <= 0.05:
            lo = k
        else:
            hi = k
    return (ordered[lo], ordered[-1 - lo]) if lo >= 0 else None


def exit_test(
    data: Sequence[Sample], i: int, h: int, sign: int, plan: Plan
) -> tuple[float, str]:
    entry = data[i + 1].bar.opening
    for j in range(i + 1, i + 1 + h):
        bar = data[j].bar
        opening = float((bar.opening - entry) * 10000 * sign / entry)
        if opening <= -plan.stop:
            return opening, "stop"
        high, low = (bar.high, bar.low) if sign == 1 else (bar.low, bar.high)
        stop = (low - entry) * 10000 * sign <= -plan.stop * entry
        target = (high - entry) * 10000 * sign >= plan.target * entry
        if opening >= plan.target:
            return float(plan.target), "target"
        if stop:
            return -float(plan.stop), "ambiguous" if target else "stop"
        if target:
            return float(plan.target), "target"
    return forward(data, i, h) * sign, "time"


def forward(data: Sequence[Sample], i: int, h: int) -> float:
    entry = data[i + 1].bar.opening
    return float((data[i + 1 + h].bar.opening - entry) * 10000 / entry)


@dataclass(frozen=True)
class Effect:
    pairs: int
    blocks: int
    wins: int
    net: float | None
    excess: float | None
    adjusted: float | None
    median_block: float | None
    interval: tuple[float, float] | None

    def passes(self) -> bool:
        return (
            self.adjusted is not None
            and self.adjusted <= 0.05
            and self.wins * 2 > self.blocks
            and (self.excess or 0) > 0
            and (self.net or 0) > 0
        )


def effect(
    data: Sequence[Sample],
    pairs: list[tuple[int, int]],
    h: int,
    block: int,
    sign: int,
    cost: float,
    family: int,
) -> Effect:
    totals: dict[int, float] = defaultdict(float)
    counts: Counter[int] = Counter()
    gross = 0.0
    for i, j in pairs:
        outcome = forward(data, i, h) * sign
        gross += outcome
        totals[i // block] += outcome - forward(data, j, h) * sign
        counts[i // block] += 1
    means = [value / counts[k] for k, value in totals.items()]
    wins = sum(x > 0 for x in means)
    blocks = sum(x != 0 for x in means)
    n = len(pairs)
    adjusted = (
        min(1.0, family * sign_probability(wins, blocks))
        if n >= 30 and blocks >= 12
        else None
    )
    return Effect(
        n,
        blocks,
        wins,
        gross / n - cost if n else None,
        sum(totals.values()) / n if n else None,
        adjusted,
        median(means) if means else None,
        median_interval(means),
    )


def diagnostics(
    data: Sequence[Sample],
    events: Sequence[Event],
    pairs: list[tuple[int, int]],
    h: int,
    sign: int,
    cost: float,
    plan: Plan,
) -> dict[str, object]:
    years: dict[int, list[float]] = defaultdict(list)
    regimes: dict[str, list[float]] = defaultdict(list)
    hits: Counter[str] = Counter()
    exits = 0.0
    for i, _ in pairs:
        net = forward(data, i, h) * sign - cost
        years[data[i].bar.closed_at.year].append(net)
        regimes[events[i].context[1]].append(net)
        value, reason = exit_test(data, i, h, sign, plan)
        hits[reason] += 1
        exits += value - cost
    return {
        "years": [(str(k), len(v), sum(v) / len(v)) for k, v in sorted(years.items())],
        "regimes": [(k, len(v), sum(v) / len(v)) for k, v in sorted(regimes.items())],
        "exit_net": exits / len(pairs) if pairs else None,
        "hits": dict(hits),
    }


def scan_frame(
    samples: Sequence[Sample],
    source: str,
    clock: str,
    names: tuple[str, ...],
    poll: Poll,
) -> list[Event]:
    if names or clock == "base":
        context = (
            ContextScanner(source, names) if any("@" in n for n in names) else None
        )
        return detect(
            samples, source in ("us-equity-session", "us-equity-series"), poll, context
        )
    out = []
    segment = 0
    regime = "unknown"
    frame = ClosedFrame(clock, source)
    for i, sample in enumerate(samples):
        if i % 4096 == 0:
            poll()
        if sample.reset:
            frame = ClosedFrame(clock, source)
            segment += 1
            regime = "unknown"
        if not frame.update(sample.bar, sample.slot, sample.session_end):
            out.append(Event(frozenset(), (None, "unknown"), segment))
            continue
        obs = frame.history[-1]
        out.append(
            Event(
                obs.events - SESSION_EVENTS,
                (sample.slot, regime if frame.count >= 148 else "unknown"),
                segment,
            )
        )
        regime = obs.regime
    return out


def overlap(events: Sequence[Event], poll: Poll) -> dict[tuple[str, str], float]:
    counts: Counter[str] = Counter()
    shared: Counter[tuple[str, str]] = Counter()
    for i, event in enumerate(events):
        if i % 8192 == 0:
            poll()
        if event.context[1] != "unknown":
            counts.update(event.names)
            shared.update(combinations(sorted(event.names), 2))
    return {
        pair: n / (counts[pair[0]] + counts[pair[1]] - n)
        for pair, n in shared.items()
        if n >= 3
    }


def match(
    data: Sequence[Sample],
    events: Sequence[Event],
    h: int,
    block: int,
    gap: int,
    names: tuple[str, ...],
    poll: Poll,
) -> Matches:
    pairs: Matches = {}
    if names:
        compare_joint(data, events, h, 0, block, 1, names, poll, gap, pairs)
    else:
        compare(data, events, h, 0, block, 1, poll, gap, pairs)
    return pairs


def select_pairs(
    data: Sequence[Sample],
    train: Matches,
    h: int,
    similar: dict[tuple[str, str], float],
) -> list[tuple[str, ...]]:
    scores = {}
    for (name, _), pairs in train.items():
        if len(pairs) >= 3:
            scores[name] = abs(
                sum(forward(data, i, h) - forward(data, j, h) for i, j in pairs)
                / len(pairs)
            )
    top = sorted(scores, key=lambda key: (-scores[key], key))[:8]
    return [
        tuple(sorted(pair))
        for pair in combinations(top, 2)
        if similar.get((min(pair), max(pair)), 0) < 0.8
    ][:3]


def evaluate(
    samples: Sequence[Sample],
    source: str,
    names: tuple[str, ...],
    plan: Plan,
    cost: float,
    family: int,
    poll: Poll,
) -> list[dict[str, object]]:
    split = len(samples) * 7 // 10
    train, test = samples[:split], samples[split:]
    reports = []
    for clock in plan.clocks(source, names):
        rules = tuple(Condition.parse(n) for n in names)
        base = (
            252
            if source in ("us-equity-daily", "pattern-daily")
            else 720
            if "2h" in frames(source)
            else 7800
        )
        block, gap = matching_limits(
            source, rules, max(base, 2 * max(plan.horizons) + 144)
        )
        if clock != "base" and not names:
            gap = max(
                148 * frames(source)[clock],
                20 * (390 if "5m" in frames(source) else 24)
                if clock not in ("1d", "1w", "1mo")
                else 0,
            )
            block = max(block, 4 * gap)
        events = scan_frame(samples, source, clock, names, poll)
        early, late = events[:split], events[split:]
        similar = overlap(early, poll) if not names else {}
        rows: list[dict[str, object]] = []
        searched = []
        for h in plan.horizons:
            poll()
            train_pairs = match(train, early, h, block, gap, names, poll)
            choices = (
                select_pairs(train, train_pairs, h, similar) if plan.auto_pairs else []
            )
            searched.append({"horizon": h, "pairs": choices})
            for group in [names, *choices]:
                if group:
                    if group != names:
                        train_pairs = match(train, early, h, block, gap, group, poll)
                    patterns = ["+".join(group)]
                else:
                    patterns = list(
                        EVENTS
                        if clock == "base"
                        else (n for n in EVENTS if n not in SESSION_EVENTS)
                    )
                test_pairs = match(test, late, h, block, gap, group, poll)
                controls = (
                    ["+".join(c) or "none" for c in contrasts(group)]
                    if group
                    else ["none"]
                )
                for pattern in patterns:
                    if not any(
                        (pattern, c) in train_pairs or (pattern, c) in test_pairs
                        for c in controls
                    ):
                        continue
                    for sign in (1, -1):
                        discovery = [
                            effect(
                                train,
                                train_pairs.get((pattern, c), []),
                                h,
                                block,
                                sign,
                                cost,
                                family,
                            )
                            for c in controls
                        ]
                        validation = [
                            effect(
                                test,
                                test_pairs.get((pattern, c), []),
                                h,
                                block,
                                sign,
                                cost,
                                family,
                            )
                            for c in controls
                        ]
                        sufficient = all(
                            x.adjusted is not None for x in discovery + validation
                        )
                        confirmed = all(x.passes() for x in discovery + validation)
                        net = validation[0].net
                        grade = (
                            "stable"
                            if confirmed and net is not None and net > (cost or 10)
                            else "sensitive"
                            if confirmed
                            else "unconfirmed"
                            if sufficient
                            else "insufficient"
                        )
                        rows.append(
                            {
                                "pattern": pattern,
                                "horizon": h,
                                "side": "long" if sign == 1 else "short",
                                "grade": grade,
                                "cost_scenarios": [
                                    (fee, net + cost - fee if net is not None else None)
                                    for fee in (
                                        (0, cost, 2 * cost) if cost else (0, 5, 10)
                                    )
                                ],
                                "controls": controls,
                                "discovery": discovery,
                                "validation": validation,
                                **diagnostics(
                                    test,
                                    late,
                                    test_pairs.get((pattern, "none"), []),
                                    h,
                                    sign,
                                    cost,
                                    plan,
                                ),
                            }
                        )
        reports.append(
            {
                "frame": clock,
                "block": block,
                "gap": gap,
                "split": test[0].bar.opened_at,
                "searched": searched,
                "overlap": [
                    (a, b, value)
                    for (a, b), value in sorted(
                        similar.items(), key=lambda x: (-x[1], x[0])
                    )
                    if value >= 0.8
                ],
                "rows": rows,
            }
        )
    return reports
