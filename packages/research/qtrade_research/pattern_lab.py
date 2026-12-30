"""Development-only matched event studies on a single instrument."""

from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from math import exp, lgamma, log
from statistics import median

from qtrade_engine.backtest import Candle
from qtrade_engine.pattern_context import (
    Condition,
    ContextScanner,
    frames,
    validate_conditions,
    warmup,
)
from qtrade_engine.scanner import EVENTS, PatternScanner

from qtrade_research.backtest import encode_json


@dataclass(frozen=True, slots=True)
class Sample:
    bar: Candle
    slot: int | None = None
    session_open: bool = False
    reset: bool = False
    session_end: bool = False


@dataclass(frozen=True, slots=True)
class Event:
    names: frozenset[str]
    context: tuple[int | None, str]
    segment: int
    evidence: tuple[tuple[str, datetime], ...] = ()


def detect(
    samples: Sequence[Sample],
    minute: bool,
    poll: Callable[[], None] | None = None,
    context: ContextScanner | None = None,
) -> list[Event]:
    scanner = PatternScanner()
    events = []
    segment = 0
    regime = "unknown"
    for i, x in enumerate(samples):
        if poll and i % 4096 == 0:
            poll()
        if i and samples[i - 1].bar.closed_at > x.bar.opened_at:
            raise ValueError("Overlapping samples")
        if x.reset:
            if context:
                context.reset()
            segment += 1
            scanner = PatternScanner()
            regime = "unknown"
        obs = scanner.update(
            x.bar,
            slot=0
            if context
            and context.source in ("us-equity-daily", "pattern-daily", "pattern-spot-daily")
            else x.slot,
            session_open=x.session_open,
            session_minutes=minute,
        )
        if context:
            match = context.update(obs, x.slot, x.session_end)
            previous = regime if match.ready else "unknown"
            if match.ready and any(
                rule.frame == "base" and rule.event in ("trend_up", "trend_down", "sideways")
                for rule in context.rules
            ):
                previous = "all"
            events.append(Event(match.names, (x.slot, previous), segment, match.observed_at))
        else:
            events.append(Event(obs.events, (x.slot, regime), segment))
        regime = obs.regime
    return events


DEFAULT_HORIZONS = (1, 5, 10, 20)
MIN_PAIRS = 30
MIN_BLOCKS = 12


def minimum_blocks(family: int) -> int:
    # Two-sided probability with unanimous signs is 2 / 2**blocks.
    return max(MIN_BLOCKS, (40 * family - 1).bit_length())


def native_block(source: str) -> int:
    if source in ("us-equity-daily", "pattern-daily"):
        return 252
    if source == "pattern-spot-daily":
        return 365
    if source in ("us-equity-session", "us-equity-series", "pattern-minute"):
        return 7800
    return 720


def study_family(names: tuple[str, ...], horizons: tuple[int, ...], studies: int) -> int:
    choices = len(EVENTS) + (len(contrasts(names)) if names else 0)
    return choices * len(horizons) * studies


def sign_probability(wins: int, total: int) -> float:
    """Two-sided exact sign test on non-tied block means."""
    k = min(wins, total - wins)
    mass = exp(lgamma(total + 1) - lgamma(k + 1) - lgamma(total - k + 1) - total * log(2))
    tail = mass
    while k and mass > tail * 1e-16:
        mass *= k / (total - k + 1)
        tail += mass
        k -= 1
    return min(1.0, 2 * tail)


@dataclass(frozen=True, slots=True)
class Result:
    pattern: str
    horizon: int
    occurrences: int
    censored: int
    pairs: int
    blocks: int
    positive_blocks: int
    mean_net_bps: float | None
    median_net_bps: float | None
    hit_rate: float | None
    control_bps: float | None
    excess_bps: float | None
    favorable_bps: float | None
    adverse_bps: float | None
    p_value: float | None
    adjusted_p: float | None
    status: str
    examples: list[dict[str, object]]
    comparator: str
    eligible_controls: int


Matches = dict[tuple[str, str], list[tuple[int, int]]]


class Comparison:
    def __init__(self) -> None:
        self.count = self.censored = 0
        self.last_exit = -1
        self.eligible_controls = 0
        self.returns: list[float] = []
        self.controls = self.favorable = self.adverse = 0.0
        self.differences: dict[int, float] = defaultdict(float)
        self.examples: list[dict[str, object]] = []

    def add(self, data: Sequence[Sample], i: int, j: int, h: int, cost: float, block: int) -> None:
        entry = data[i + 1].bar.opening
        exit_price = data[i + 1 + h].bar.opening
        net = float((exit_price - entry) * 10000 / entry) - cost
        control_entry = data[j + 1].bar.opening
        control = (
            float((data[j + 1 + h].bar.opening - control_entry) * 10000 / control_entry) - cost
        )
        held = data[i + 1 : i + 1 + h]
        self.favorable += float((max(x.bar.high for x in held) - entry) * 10000 / entry)
        self.adverse += float((min(x.bar.low for x in held) - entry) * 10000 / entry)
        self.controls += control
        self.returns.append(net)
        self.differences[block] += net - control
        self.last_exit = i + 1 + h
        if len(self.examples) < 5:
            self.examples.append(
                {
                    "signal": data[i].bar.closed_at.isoformat(),
                    "control": data[j].bar.closed_at.isoformat(),
                    "entry": data[i + 1].bar.opened_at.isoformat(),
                    "exit": data[i + 1 + h].bar.opened_at.isoformat(),
                    "net_bps": net,
                }
            )

    def result(self, name: str, h: int, family: int, comparator: str = "none") -> Result:
        n = len(self.returns)
        wins = sum(x > 0 for x in self.differences.values())
        blocks = sum(x != 0 for x in self.differences.values())
        p = sign_probability(wins, blocks) if blocks >= MIN_BLOCKS and n >= MIN_PAIRS else None
        adjusted = min(1.0, p * family) if p is not None else None
        mean = sum(self.returns) / n if n else None
        excess = sum(self.differences.values()) / n if n else None
        status = "insufficient"
        if adjusted is not None and excess is not None:
            status = "limited" if blocks < minimum_blocks(family) else "inconclusive"
            if adjusted <= 0.05 and (2 * wins - blocks) * excess > 0:
                status = "positive" if excess > 0 else "negative"
        return Result(
            name,
            h,
            self.count,
            self.censored,
            n,
            blocks,
            wins,
            mean,
            median(self.returns) if n else None,
            sum(x > 0 for x in self.returns) / n if n else None,
            self.controls / n if n else None,
            excess,
            self.favorable / n if n else None,
            self.adverse / n if n else None,
            p,
            adjusted,
            status,
            self.examples,
            comparator,
            self.eligible_controls if "+" in name else n,
        )


def compare(
    data: Sequence[Sample],
    events: Sequence[Event],
    horizon: int,
    cost: float,
    block_size: int,
    family: int,
    poll: Callable[[], None] | None = None,
    embargo: int = 140,
    matches_out: Matches | None = None,
) -> list[Result]:
    stats = {name: Comparison() for name in EVENTS}
    candidates: dict[tuple[int | None, str], deque[int]] = defaultdict(deque)
    for i, event in enumerate(events):
        if poll and i % 16384 == 0:
            poll()
        if i % block_size == 0:
            candidates.clear()
        eligible = i - horizon - embargo - 2
        if eligible >= 0 and eligible // block_size == i // block_size:
            candidates[events[eligible].context].append(eligible)
        if event.context[1] == "unknown":
            continue
        queue = candidates[event.context]
        for name in sorted(event.names):
            row = stats[name]
            row.count += 1
            end = i + 1 + horizon
            if (
                end >= len(data)
                or events[end].segment != event.segment
                or end // block_size != i // block_size
            ):
                row.censored += 1
                continue
            for j in reversed(queue):
                if j <= row.last_exit or events[j].segment != event.segment:
                    break
                if name not in events[j].names:
                    if matches_out is not None:
                        matches_out.setdefault((name, "none"), []).append((i, j))
                    else:
                        row.add(data, i, j, horizon, cost, i // block_size)
                    row.last_exit = end
                    break
    return [s.result(name, horizon, family) for name, s in stats.items()]


def canonical_combination(names: Sequence[str]) -> tuple[str, ...]:
    if not names:
        return ()
    names = tuple(Condition.parse(key).key for key in names)
    if not 2 <= len(names) <= 4 or len(set(names)) != len(names):
        raise ValueError("Select two to four distinct catalog events")
    return tuple(sorted(names))


def contrasts(names: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    components = tuple((name,) for name in names)
    omissions = tuple(tuple(n for n in names if n != drop) for drop in names)
    return ((), *components, *(omissions if len(names) > 2 else ()))


def compare_joint(
    data: Sequence[Sample],
    events: Sequence[Event],
    horizon: int,
    cost: float,
    block_size: int,
    family: int,
    names: tuple[str, ...],
    poll: Callable[[], None] | None = None,
    embargo: int = 140,
    matches_out: Matches | None = None,
) -> list[Result]:
    """Match the same joint events to every comparator before inspecting returns."""
    selected = frozenset(names)
    rows = {frozenset(c): Comparison() for c in contrasts(names)}
    controls: dict[tuple[int | None, str], dict[frozenset[str], int]] = defaultdict(dict)
    last_exit = -1
    for i, event in enumerate(events):
        if poll and i % 16384 == 0:
            poll()
        if i % block_size == 0 or (i and event.segment != events[i - 1].segment):
            controls.clear()
        eligible = i - horizon - embargo - 2
        if eligible > last_exit and eligible // block_size == i // block_size:
            other = events[eligible]
            mask = other.names & selected
            if other.segment == event.segment and mask in rows:
                controls[other.context][mask] = eligible
        if event.context[1] == "unknown" or not selected <= event.names:
            continue
        end = i + 1 + horizon
        censored = (
            end >= len(data)
            or events[end].segment != event.segment
            or end // block_size != i // block_size
        )
        for row in rows.values():
            row.count += 1
            row.censored += int(censored)
        matches = controls[event.context]
        if not censored:
            for key in matches:
                rows[key].eligible_controls += 1
        if censored or len(matches) != len(rows):
            continue
        for mask, row in rows.items():
            if matches_out is not None:
                matches_out.setdefault(
                    ("+".join(names), "+".join(sorted(mask)) or "none"), []
                ).append((i, matches[mask]))
                continue
            row.add(data, i, matches[mask], horizon, cost, i // block_size)
            if event.evidence and len(row.returns) <= 5:
                row.examples[-1]["matched_closes"] = dict(event.evidence)
        last_exit = end
        controls.clear()
    return [
        row.result("+".join(names), horizon, family, "+".join(sorted(mask)) or "none")
        for mask, row in rows.items()
    ]


def shortlist(results: list[Result]) -> list[dict[str, object]]:
    groups: dict[tuple[str, int], list[Result]] = defaultdict(list)
    for result in results:
        groups[result.pattern, result.horizon].append(result)
    return [
        {
            "events": name.split("+"),
            "horizon": horizon,
            "mean_net_bps": rows[0].mean_net_bps,
            "minimum_excess_bps": min(r.excess_bps or 0 for r in rows),
            "worst_adjusted_p": max(r.adjusted_p or 0 for r in rows),
            "pairs": rows[0].pairs,
        }
        for (name, horizon), rows in groups.items()
        if all(row.status == "positive" and (row.mean_net_bps or 0) > 0 for row in rows)
    ]


def study(
    samples: Sequence[Sample],
    instrument: str,
    source: str,
    digest: str,
    *,
    horizons: tuple[int, ...] = DEFAULT_HORIZONS,
    cost_bps: Decimal,
    studies: int = 1,
    research_plan: dict[str, object] | None = None,
    calendar_sha256: str | None = None,
    combination: tuple[str, ...] = (),
    parent_id: str | None = None,
    block_size: int = 1000,
    poll: Callable[[], None] | None = None,
) -> dict[str, object]:
    if not samples or not horizons or len(set(horizons)) != len(horizons) or len(horizons) > 10:
        raise ValueError("Select data and one to ten unique horizons")
    if (
        type(studies) is not int
        or not 1 <= studies <= 1000000
        or not cost_bps.is_finite()
        or not 0 <= cost_bps < 10000
        or type(block_size) is not int
        or not 10 <= block_size <= 50000
        or any(
            type(h) is not int or not 1 <= h <= 250 or 2 * h + 143 >= block_size for h in horizons
        )
    ):
        raise ValueError("Invalid study settings")
    names = canonical_combination(combination)
    rules = validate_conditions(names, source)
    context = ContextScanner(source, names) if any("@" in key for key in names) else None
    block_size, embargo = matching_limits(source, rules, block_size)
    needs_calendar = source in ("pattern-minute", "pattern-daily")
    config = {
        "version": 3 if context else 2,
        "evidence_version": 4 if needs_calendar else 2,
        **({"calendar_sha256": calendar_sha256} if needs_calendar else {}),
        **({"research_plan": research_plan} if research_plan else {}),
        "clock": context.clock if context else "base",
        "horizon_unit": "native_bars",
        "conditions": rules,
        "combination": names,
        "parent_id": parent_id,
        "instrument": instrument,
        "source": source,
        "sha256": digest,
        "bars": len(samples),
        "first": samples[0].bar.opened_at.isoformat(),
        "last": samples[-1].bar.closed_at.isoformat(),
        "cost_bps": str(cost_bps),
        "horizons": horizons,
        "studies": studies,
        "block_size": block_size,
        "embargo_bars": embargo,
        "method": "paired-block-sign-embargo-v1",
    }
    family = study_family(names, horizons, studies)
    events = detect(
        samples,
        source in ("us-equity-session", "us-equity-series", "pattern-minute"),
        poll,
        context,
    )
    results = [
        row
        for h in horizons
        for row in (
            compare_joint(
                samples, events, h, float(cost_bps), block_size, family, names, poll, embargo
            )
            if names
            else compare(samples, events, h, float(cost_bps), block_size, family, poll)
        )
    ]
    results.sort(
        key=lambda x: (
            x.adjusted_p is None,
            x.adjusted_p,
            x.p_value,
            -x.pairs,
            x.pattern,
            x.horizon,
        )
    )
    return {
        "id": sha256(encode_json(config).encode()).hexdigest(),
        "config": config,
        "family_size": family,
        "results": results,
        "candidates": shortlist(results),
    }


def matching_limits(source: str, rules: tuple[Condition, ...], block_size: int) -> tuple[int, int]:
    embargo = 140
    if any("@" in r.key for r in rules):
        embargo = max(
            140,
            max(
                (max(140, warmup(r.event)) + r.window + r.lag) * frames(source)[r.frame]
                for r in rules
            ),
        )
        if any(r.event == "high_volume" and r.frame not in ("1d", "1w", "1mo") for r in rules):
            session = (
                390
                if source in ("us-equity-session", "us-equity-series", "pattern-minute")
                else 1
                if source in ("us-equity-daily", "pattern-daily", "pattern-spot-daily")
                else 24
            )
            embargo = max(
                embargo,
                20 * session
                + max(
                    (r.window + r.lag) * frames(source)[r.frame]
                    for r in rules
                    if r.event == "high_volume"
                ),
            )
        block_size = max(block_size, 4 * embargo)
    return block_size, embargo
