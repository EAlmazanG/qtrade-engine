"""Align external predicates at target decision closes before looking at outcomes."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from qtrade_engine.pattern_context import ContextScanner
from qtrade_engine.scanner import PatternScanner

from qtrade_research.pattern_lab import Event, Sample


@dataclass(frozen=True, slots=True)
class Link:
    instrument: str
    unit: str
    source: str
    condition: str
    max_age_minutes: int

    @property
    def key(self) -> str:
        return f"{self.instrument}|{self.unit}|{self.condition}"


@dataclass(frozen=True, slots=True)
class Reading:
    available: datetime
    hit: bool | None


def readings(
    link: Link, data: Sequence[Sample], poll: Callable[[], None]
) -> Iterator[Reading]:
    clock = ContextScanner(link.source, (link.condition,), require_trigger=False)
    scanner = PatternScanner()
    for i, sample in enumerate(data):
        if i % 4096 == 0:
            poll()
        if sample.reset:
            clock.reset()
            scanner = PatternScanner()
        obs = scanner.update(
            sample.bar,
            slot=0 if link.unit == "1d" else sample.slot,
            session_open=sample.session_open,
            session_minutes=link.unit == "1m",
        )
        match = clock.update(obs, sample.slot, sample.session_end)
        if match.tick or sample.reset:
            yield Reading(
                sample.bar.closed_at, bool(match.names) if match.ready else None
            )


def align(
    samples: Sequence[Sample],
    events: list[Event],
    links: Sequence[tuple[Link, Sequence[Sample]]],
    poll: Callable[[], None],
) -> None:
    streams = [readings(link, data, poll) for link, data in links]
    pending = [next(stream, None) for stream in streams]
    current: list[Reading | None] = [None] * len(links)
    ages = [timedelta(minutes=link.max_age_minutes) for link, _ in links]
    for i, (sample, event) in enumerate(zip(samples, events, strict=True)):
        if i % 4096 == 0:
            poll()
        if sample.reset:
            current = [None] * len(links)
        close = sample.bar.closed_at
        for j, stream in enumerate(streams):
            while (point := pending[j]) is not None and point.available <= close:
                current[j] = point
                pending[j] = next(stream, None)
        if event.context[1] == "unknown":
            continue
        evidence = []
        hits = set()
        for (link, _), point, age in zip(links, current, ages, strict=True):
            if point is None or point.hit is None or close - point.available > age:
                break
            evidence.append((link.key, point.available))
            if point.hit:
                hits.add(link.key)
        else:
            events[i] = Event(
                event.names | hits,
                event.context,
                event.segment,
                event.evidence + tuple(evidence),
            )
            # Consume even negative readings so controls follow the same sampling rule.
            current = [None] * len(links)
            continue
        events[i] = Event(frozenset(), (sample.slot, "unknown"), event.segment)
