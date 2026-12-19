from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import ROUND_DOWN, Context, Decimal, localcontext
from functools import partial
from hashlib import sha256
from math import prod

from qtrade_adapters.kraken import load_hourly

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    ResearchSourceFormat,
    load_equity_history,
)
from qtrade_research.block_bootstrap import DRAWS, MINIMUM_FOLDS, grid_excess_test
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

MAX_JOINT_WORK = 12_000_000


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
    *,
    window_notional: Decimal | None = None,
    joint_diagnostic: bool = False,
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
    if window_notional is not None and (
        not window_notional.is_finite()
        or not Decimal(0) < window_notional <= spec.parameters.initial_cash
    ):
        raise ValueError("Window notional must be positive and fit the starting cash")
    read_window: Callable[[Window], CandleWindow]
    equity = source_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT)
    if (
        source_format == EQUITY_FORMAT
        or source_format == EQUITY_SERIES_FORMAT
        or source_format == EQUITY_DAILY_FORMAT
    ):
        if spec.parameters.order_quantity != spec.parameters.order_quantity.to_integral_value():
            raise ValueError("Equity experiments require a whole-share order quantity")
        sessions = load_equity_history(raw, instrument, source_format)
        read_window = partial(equity_window, sessions, daily=source_format == EQUITY_DAILY_FORMAT)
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
        results: list[FixedFold] = []
        quantities: list[Decimal] = []
        quantum = Decimal(1) if equity else Decimal("0.00000001")
        for fold in folds:
            window = read_window(fold.validation)
            parameters = spec.parameters
            if window_notional is not None:
                quantity = (window_notional / window.scored[0].opening).quantize(
                    quantum, rounding=ROUND_DOWN
                )
                if quantity == 0:
                    raise ValueError(
                        "Window notional is too small for the replay quantity increment"
                    )
                quantities.append(quantity)
                parameters = replace(parameters, order_quantity=quantity)
            results.append(
                FixedFold(
                    window.scored[0].opened_at,
                    window.scored[-1].closed_at,
                    score(window, parameters, None, costs),
                    tuple(score(window, parameters, item, costs) for item in spec.candidates),
                )
            )
        entries = [asdict(fold) for fold in results]
        sizing = {}
        if window_notional is not None:
            for entry, quantity in zip(entries, quantities, strict=True):
                entry["order_quantity"] = quantity
            sizing = {
                "window_notional": window_notional,
                "quote_currency": "USD" if equity else "EUR",
                "quantity_increment": quantum,
            }
        diagnostic = {"joint_diagnostic": _joint_grid(results)} if joint_diagnostic else {}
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
            "folds": entries,
            **sizing,
            **diagnostic,
        }


def _joint_grid(folds: list[FixedFold]) -> dict[str, object]:
    count = len(folds)
    settings = len(folds[0].trials)
    result: dict[str, object] = {
        "method": "joint-centered-moving-block-maximum-v1",
        "fold_count": count,
        "setting_count": settings,
    }
    differences: list[list[Decimal]] = []
    for fold in folds:
        returns = [
            trial.metrics.net_return
            for trial in (fold.benchmark, *fold.trials)
            if trial.status == "completed" and trial.metrics is not None
        ]
        if len(returns) != settings + 1:
            return {**result, "unavailable_reason": "incomplete_paired_grid"}
        differences.append([value - returns[0] for value in returns[1:]])
    if count < MINIMUM_FOLDS:
        return {**result, "unavailable_reason": "insufficient_folds"}
    if settings < 2:
        return {**result, "unavailable_reason": "insufficient_settings"}
    if DRAWS * count * settings > MAX_JOINT_WORK:
        return {**result, "unavailable_reason": "joint_resample_budget_exceeded"}
    return {**result, "unavailable_reason": None, **grid_excess_test(differences)}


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
