"""Measure lagged price relationships on closed development bars."""

import argparse
import json
from collections.abc import Iterator, Sequence
from datetime import timedelta
from statistics import StatisticsError, correlation

from qtrade_research.pattern_lab import Sample

from app.db.session import SessionLocal
from app.modules.datasets.series_catalog import describe, resolve
from app.modules.pattern_worker import load_samples


def aligned_pairs(
    target: Sequence[Sample], context: Sequence[Sample], max_age: timedelta
) -> Iterator[tuple[Sample, Sample]]:
    """Use each completed context bar once, at the first eligible target open."""
    if max_age < timedelta(0):
        raise ValueError("Negative context age")
    index = 0
    for sample in target:
        opened = sample.bar.opened_at
        start = index
        while index < len(context) and context[index].bar.closed_at <= opened:
            index += 1
        if index == start or sample.reset:
            continue
        previous = context[index - 1]
        if not previous.reset and opened - previous.bar.closed_at <= max_age:
            yield previous, sample


def relationship(target_id: str, context_id: str, max_age_minutes: int = 0) -> dict[str, object]:
    with SessionLocal() as db:
        target, context = (resolve(db, key) for key in (target_id, context_id))
        left, right = describe(db, [target, context])
        same = left.instrument_key == right.instrument_key
        if same and left.timeframe == right.timeframe:
            raise ValueError("Versions of one series are not separate signals")
        pairs = aligned_pairs(
            load_samples(db, target), load_samples(db, context), timedelta(minutes=max_age_minutes)
        )
        x, y = [], []
        first = last = None
        for previous, outcome in pairs:
            first = first or outcome.bar.opened_at.isoformat()
            last = outcome.bar.closed_at.isoformat()
            x.append(float(previous.bar.closing / previous.bar.opening - 1))
            y.append(float(outcome.bar.closing / outcome.bar.opening - 1))
    try:
        coefficient = correlation(x, y) if len(x) >= 3 else None
    except StatisticsError:
        coefficient = None
    return {
        "target": left.model_dump(mode="json"),
        "context": right.model_dump(mode="json"),
        "relationship": "same_instrument" if same else "cross_asset",
        "max_age_minutes": max_age_minutes,
        "pairs": len(x),
        "first": first,
        "last": last,
        "lagged_open_close_pearson": coefficient,
        "descriptive_only": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target")
    parser.add_argument("context")
    parser.add_argument("--max-age-minutes", type=int, default=0)
    args = parser.parse_args()
    try:
        result = relationship(args.target, args.context, args.max_age_minutes)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, allow_nan=False))
