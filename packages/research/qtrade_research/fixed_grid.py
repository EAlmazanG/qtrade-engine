from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Context, Decimal, localcontext
from functools import partial
from hashlib import sha256
from math import prod

from qtrade_adapters.kraken import load_hourly

from qtrade_research.backtest import (
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    ResearchSourceFormat,
    load_equity_history,
)
from qtrade_research.experiment import (
    CandleWindow,
    Trial,
    Window,
    candle_window,
    digest,
    equity_window,
    identify,
    plan_folds,
    score,
)
from qtrade_research.experiment_spec import Candidate, CostScenario, ExperimentSpec


@dataclass(frozen=True)
class FixedFold:
    opened_at: datetime
    closed_at: datetime
    benchmark: Trial
    trials: tuple[Trial, ...]


def compare_fixed_grid(
    raw: bytes,
    instrument: str,
    source_format: ResearchSourceFormat,
    spec: ExperimentSpec,
    report: object,
    scenario: str,
) -> dict[str, object]:
    identity = digest(asdict(identify(sha256(raw).hexdigest(), instrument, source_format, spec)))
    if (
        not isinstance(report, dict)
        or report.get("schema_version") != 1
        or report.get("experiment_id") != identity
        or digest(report.get("identity")) != identity
    ):
        raise ValueError("Provide the original development data and configuration for this report")
    costs = next(
        (
            item
            for item in (CostScenario("base", Decimal(1)), *spec.stress)
            if item.name == scenario
        ),
        None,
    )
    if costs is None:
        raise ValueError("Scenario is not part of the experiment")
    read_window: Callable[[Window], CandleWindow]
    if source_format == EQUITY_FORMAT or source_format == EQUITY_SERIES_FORMAT:
        if spec.parameters.order_quantity != spec.parameters.order_quantity.to_integral_value():
            raise ValueError("Equity experiments require a whole-share order quantity")
        sessions = load_equity_history(raw, instrument, source_format)
        read_window = partial(equity_window, sessions)
        count = sum(len(session.candles) for session in sessions)
    else:
        candles = load_hourly(raw, instrument, source_format).candles
        read_window = partial(candle_window, candles)
        count = len(candles)
    folds = plan_folds(count, spec.windows)
    replays = len(folds) * (len(spec.candidates) + 1)
    work = replays * (spec.windows.test_bars + spec.windows.warmup_bars)
    if replays > spec.budget.max_replays or work > spec.budget.max_bar_work:
        raise ValueError("Fixed-grid comparison exceeds the configured replay or bar budget")

    with localcontext(Context(prec=34)):
        results = []
        for fold in folds:
            window = read_window(fold.validation)
            results.append(
                FixedFold(
                    window.scored[0].opened_at,
                    window.scored[-1].closed_at,
                    score(window, spec.parameters, None, costs),
                    tuple(score(window, spec.parameters, item, costs) for item in spec.candidates),
                )
            )
        return {
            "schema_version": 1,
            "method": "fixed-grid-development-only-v1",
            "experiment_id": identity,
            "source_report_sha256": digest(report),
            "scenario": asdict(costs),
            "replays": replays,
            "bar_work": work,
            "compounded_benchmark_return": _compound(tuple(fold.benchmark for fold in results)),
            "parameters": [
                _summary(candidate, tuple(fold.trials[index] for fold in results))
                for index, candidate in enumerate(spec.candidates)
            ],
            "folds": [asdict(fold) for fold in results],
        }


def _compound(trials: tuple[Trial, ...]) -> Decimal | None:
    factors = [
        1 + trial.metrics.net_return
        for trial in trials
        if trial.status == "completed" and trial.metrics is not None
    ]
    return prod(factors, start=Decimal(1)) - 1 if len(factors) == len(trials) else None


def _summary(candidate: Candidate, trials: tuple[Trial, ...]) -> dict[str, object]:
    return {
        "parameters": {"threshold": candidate}
        if isinstance(candidate, Decimal)
        else asdict(candidate),
        "compounded_net_return": _compound(trials),
        "completed_folds": sum(trial.status == "completed" for trial in trials),
    }
