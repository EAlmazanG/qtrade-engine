"""Reproducible stress tests of the matched block screen on synthetic outcomes."""

import argparse
import json
from collections import Counter
from random import Random

from qtrade_engine.scanner import EVENTS

from qtrade_research.pattern_lab import sign_probability
from qtrade_research.pattern_robustness import (
    GROUP_WIDTH,
    Effect,
    Plan,
    block_effect,
    grouped_probability,
)

DISCOVERY = 70
VALIDATION = 30
COST = 1.0


def _screen(values: list[float], family: int) -> Effect:
    # Each block represents one matched observation with a zero-return control.
    gross = sum(values)
    return block_effect(dict(enumerate(values)), Counter(range(len(values))), gross, COST, family)


def _passes(early: Effect, late: Effect, family: int) -> bool:
    grouped = grouped_probability((early, late), family)
    return early.passes() and late.passes() and grouped is not None and grouped <= 0.05


def _null_family(
    random: Random, family: int, repeats: int, scale: int
) -> tuple[bool, bool, bool, bool]:
    raw = adjusted = confirmed = guarded = False
    split = DISCOVERY * scale
    for _ in EVENTS:
        values = []
        for _ in range((DISCOVERY + VALIDATION) * scale // repeats):
            values.extend([random.gauss(0, 10)] * repeats)
        early = _screen(values[:split], family)
        late = _screen(values[split:], family)
        for item in (early, late):
            raw |= sign_probability(item.wins, item.blocks) <= 0.05
            adjusted |= item.adjusted is not None and item.adjusted <= 0.05
        if early.wins * 2 < early.blocks and late.wins * 2 < late.blocks:
            early = _screen([-x for x in values[:split]], family)
            late = _screen([-x for x in values[split:]], family)
        confirmed |= early.passes() and late.passes()
        guarded |= _passes(early, late, family)
    return raw, adjusted, confirmed, guarded


def calibrate(repetitions: int, seed: int, scale: int = 1) -> dict[str, object]:
    if not 1 <= repetitions <= 10000:
        raise ValueError("Choose 1 to 10000 repetitions")
    if scale not in (1, 5):
        raise ValueError("Choose a calibration scale of 1 or 5")
    random = Random(seed)
    family = Plan((1,), False, False, 100, 200).family("kraken-ohlcvt", (), 1, 1)
    counts: Counter[str] = Counter()
    for _ in range(repetitions):
        for name, repeats in (("independent", 1), ("clustered", GROUP_WIDTH)):
            raw, corrected, confirmed, guarded = _null_family(random, family, repeats, scale)
            counts[name + "_any_raw"] += raw
            counts[name + "_any_adjusted"] += corrected
            counts[name + "_confirmed"] += confirmed
            counts[name + "_guarded"] += guarded
        discovery = _screen([random.gauss(10, 10) for _ in range(DISCOVERY * scale)], family)
        validation = [random.gauss(10, 10) for _ in range(VALIDATION * scale)]
        for name, changes in (("planted", validation), ("reversal", [x - 20 for x in validation])):
            late = _screen(changes, family)
            counts[name] += discovery.passes() and late.passes()
            counts[name + "_guarded"] += _passes(discovery, late, family)
    return {
        "version": 2,
        "seed": seed,
        "repetitions": repetitions,
        "patterns": len(EVENTS),
        "family": family,
        "blocks": [DISCOVERY * scale, VALIDATION * scale],
        "cluster_length": GROUP_WIDTH,
        "cost_bps": COST,
        "counts": dict(counts),
        "rates": {key: count / repetitions for key, count in counts.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--scale", type=int, choices=(1, 5), default=1)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10000:
        parser.error("Choose 1 to 10000 repetitions")
    print(json.dumps(calibrate(args.repetitions, args.seed, args.scale), sort_keys=True))


if __name__ == "__main__":
    main()
