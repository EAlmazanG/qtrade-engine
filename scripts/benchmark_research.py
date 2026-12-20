"""Measure replay, report encoding and window hashing on deterministic hourly bars."""

import argparse
import json
import resource
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from statistics import median
from time import perf_counter

from qtrade_adapters.kraken import Dataset
from qtrade_engine.backtest import Candle, CloseThreshold, ExecutionCosts
from qtrade_research.backtest import Parameters, create_manifest, encode_json, run_normalized
from qtrade_research.experiment import Window, candle_window


def fixture(size: int) -> Dataset:
    start = datetime(2000, 1, 1, tzinfo=UTC)
    bars = []
    for index in range(size):
        stop = start + timedelta(hours=1)
        price = Decimal(95 + index % 12)
        bars.append(Candle(start, stop, price, price + 1, price - 1, price, Decimal(20)))
        start = stop
    return Dataset(tuple(bars), 0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=int, default=100_000)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if not 2 <= args.bars <= 1_000_000 or args.repeats < 1:
        parser.error("Choose 2 to 1,000,000 bars and at least one repetition")
    data = fixture(args.bars)
    parameters = Parameters(
        CloseThreshold(Decimal(100)),
        ExecutionCosts(*map(Decimal, (2, 1, 2, 1))),
        Decimal(100000),
        Decimal(1),
    )
    manifest = create_manifest(
        sha256(f"synthetic-v1:{args.bars}".encode()).hexdigest(),
        "BTC/EUR",
        "kraken-ohlcvt",
        parameters,
    )
    timings = []
    signatures = set()
    for _ in range(args.repeats):
        start = perf_counter()
        report = run_normalized(data, manifest)
        replay = perf_counter()
        payload = encode_json(report)
        encoded = perf_counter()
        fingerprint = candle_window(data.candles, Window(1, args.bars, 0)).fingerprint
        end = perf_counter()
        signatures.add((sha256(payload.encode()).hexdigest(), fingerprint))
        timings.append((replay - start, encoded - replay, end - encoded, encoded - start))
        del report, payload
    if len(signatures) != 1:
        raise RuntimeError("Nondeterministic output")
    print(
        json.dumps(
            {
                "bars": args.bars,
                "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                * (1 if sys.platform == "darwin" else 1024),
                "repeats": args.repeats,
                "sha256": signatures.pop(),
                "median_seconds": dict(
                    zip(
                        ("replay", "encoding", "window", "replay_and_encoding"),
                        map(median, zip(*timings, strict=True)),
                        strict=True,
                    )
                ),
            }
        )
    )


if __name__ == "__main__":
    main()
