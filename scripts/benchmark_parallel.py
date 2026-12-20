"""Compare complete reports from serial and parallel development windows."""

import json
from decimal import Decimal
from hashlib import sha256
from time import perf_counter

from benchmark_research import fixture
from qtrade_engine.backtest import CloseThreshold, ExecutionCosts
from qtrade_research.backtest import Parameters, encode_json
from qtrade_research.experiment import identify, run_normalized_experiment
from qtrade_research.experiment_spec import Budget, ExperimentSpec, Rules, WindowPlan
from qtrade_research.parallel import worker_count


def main() -> None:
    data = fixture(50000)
    params = Parameters(
        CloseThreshold(Decimal(100)),
        ExecutionCosts(*map(Decimal, (2, 1, 2, 1))),
        Decimal(100000),
        Decimal(1),
    )
    spec = ExperimentSpec(
        params,
        tuple(Decimal(96) + Decimal(i) / 2 for i in range(16)),
        WindowPlan(10000, 5000, 0, 0),
        Rules(2, Decimal(1)),
        Budget(1000, 2000000),
        (),
    )
    identity = identify(sha256(b"synthetic-v1:50000").hexdigest(), "BTC/EUR", "kraken-ohlcvt", spec)
    baseline = None
    for limit in (1, 2, 4):
        start = perf_counter()
        report = run_normalized_experiment(data, identity, workers=limit)
        elapsed = perf_counter() - start
        signature = sha256(encode_json(report).encode()).hexdigest()
        if baseline and baseline != signature:
            raise RuntimeError("Parallel report differs from sequential reference")
        baseline = signature
        print(
            json.dumps(
                {
                    "workers": worker_count(
                        limit, spec, len(report.folds), report.planned_bar_work
                    ),
                    "replays": report.replays,
                    "seconds": elapsed,
                    "sha256": signature,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
