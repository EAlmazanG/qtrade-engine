"""Replay paired synthetic markets through the native and cross-asset pattern scans."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from random import Random

from qtrade_engine.backtest import Candle

from qtrade_research.pattern_lab import Sample
from qtrade_research.pattern_links import Link
from qtrade_research.pattern_robustness import Plan, evaluate, frame_limits

SOURCE = "kraken-ohlcvt"
SCENARIOS = ("null", "clustered", "persistent", "planted", "reversal")


def market(
    seed: int, scenario: str, size: int = 60 * 720, *, context_hits: set[int] | None = None
) -> list[Sample]:
    if scenario not in SCENARIOS:
        raise ValueError("Unknown synthetic scenario")
    rng = Random(seed)
    regimes = Random(f"regime-{seed}")
    time = datetime(2015, 1, 1, tzinfo=UTC)
    hour = timedelta(hours=1)
    price = Decimal(10000)
    samples = []
    response = 0
    direction = 1
    for i in range(size):
        if i % 3600 == 0:
            direction = regimes.choice((-1, 1))
        doji = rng.randrange(10) == 0
        body = rng.choice((-8, 8))
        unit = price / 10000
        close = price if doji else price + body * unit
        high = max(price, close) + 2 * unit
        low = min(price, close) - 2 * unit
        bar = Candle(time, time + hour, price, high, low, close, Decimal(100))
        samples.append(Sample(bar, time.hour))
        move = rng.randint(-10, 10)
        if scenario == "clustered" and i // 3600 % 2:
            move *= 3
        if scenario == "persistent":
            move += direction * response
        if scenario in ("planted", "reversal"):
            move += -response if scenario == "reversal" and i >= size * 7 // 10 else response
        # The previous close's signal earns the next open-to-open move.
        price = (price + move * unit).quantize(Decimal("0.00000001"))
        response = 27 if doji and (context_hits is None or i in context_hits) else -3
        time += hour
    return samples


def replay(seed: int, scenario: str) -> dict[str, object]:
    plan = Plan((1,), False, False, 100, 200)
    family = plan.family(SOURCE, (), 1, 1)
    panels = evaluate(market(seed, scenario), SOURCE, (), plan, 1.0, family, lambda: None)
    rows = panels[0]["rows"]
    assert isinstance(rows, list)
    target = next(row for row in rows if row["pattern"] == "doji" and row["side"] == "long")
    return dict(
        seed=seed,
        scenario=scenario,
        family=family,
        grades=Counter(row["grade"] for row in rows),
        doji_long=target["grade"],
        review_ready=target["review_ready"],
        discovery=asdict(target["discovery"][0]),
        validation=asdict(target["validation"][0]),
    )


def paired_context(seed: int, size: int) -> tuple[list[Sample], set[int]]:
    rng = Random(f"context-{seed}")
    hour = timedelta(hours=1)
    now = datetime(2015, 1, 1, tzinfo=UTC)
    samples = []
    hits = set()
    for i in range(size):
        hit = i % 2 == 1 and rng.randrange(2) == 0
        if hit:
            hits.add(i)
        bar = Candle(
            now, now + hour, *map(Decimal, (10000, 10012, 9988, 10000 if hit else 10008, 100))
        )
        samples.append(Sample(bar, now.hour))
        now += hour
    return samples, hits


def linked_replay(seed: int, scenario: str, blocks: int = 240) -> dict[str, object]:
    plan = Plan((1,), False, False, 100, 200)
    names = ("doji",)
    link = Link("SECOND", "1h", SOURCE, "doji@2h:1:0", 0)
    family = plan.family(SOURCE, names, 1, 1, (link.key,))
    block, _ = frame_limits(SOURCE, names, "base", plan.horizons, [link])
    size = blocks * block
    external, hits = paired_context(seed, size)
    # A target-only effect must fail against the target-alone control.
    data = (
        market(seed, "planted", size)
        if scenario == "target_only"
        else market(seed, scenario, size, context_hits=hits)
    )
    panel = evaluate(data, SOURCE, names, plan, 1.0, family, lambda: None, [(link, external)])[0]
    rows = panel["rows"]
    assert isinstance(rows, list)
    long = next((x for x in rows if x["side"] == "long"), None)
    return dict(
        seed=seed,
        scenario=scenario,
        bars=size,
        block=block,
        family=family,
        context=link.key,
        aligned=panel["aligned"],
        joint_hits=panel["joint_hits"],
        grade=long["grade"] if long else "insufficient",
        review_ready=bool(long and long["review_ready"]),
        grouped_adjusted=long["grouped_adjusted"] if long else None,
        joint_adjusted=long["joint_adjusted"] if long else None,
        discovery=[asdict(x) for x in long["discovery"]] if long else [],
        validation=[asdict(x) for x in long["validation"]] if long else [],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, choices=range(1, 21), default=1)
    parser.add_argument(
        "--linked", action="store_true", help="Test a second asset on closed two-hour bars"
    )
    args = parser.parse_args()
    scenarios = (*SCENARIOS, "target_only") if args.linked else SCENARIOS
    for seed in range(args.seeds):
        for scenario in scenarios:
            result = linked_replay(seed, scenario) if args.linked else replay(seed, scenario)
            print(json.dumps(result, allow_nan=False), flush=True)
