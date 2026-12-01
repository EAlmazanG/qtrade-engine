from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Context, Decimal, DecimalException, localcontext
from hashlib import sha256
from typing import Literal

from qtrade_adapters.kraken import Dataset, SourceFormat, load_hourly
from qtrade_engine.backtest import Candle, CloseThreshold, Strategy, run_backtest
from qtrade_engine.moving_average import MovingAverage

from qtrade_research.backtest import MODEL_VERSION, Parameters, encode_json
from qtrade_research.experiment_metrics import BuyAndHold, Metrics, summarize
from qtrade_research.experiment_spec import (
    Candidate,
    CostScenario,
    ExperimentSpec,
    MovingAverageExperimentSpec,
    WindowPlan,
)

PROTOCOL = "hourly-walk-forward-v1"
MOVING_PROTOCOL = "hourly-moving-average-walk-forward-v1"


@dataclass(frozen=True)
class Identity:
    protocol: str
    simulator: str
    strategy_version: int
    cost_model_version: int
    benchmark_version: int
    data_sha256: str
    instrument: str
    source_format: SourceFormat
    specification: ExperimentSpec


@dataclass(frozen=True)
class Window:
    start: int
    stop: int
    warmup_start: int


@dataclass(frozen=True)
class Fold:
    training: Window
    validation: Window


@dataclass(frozen=True)
class Trial:
    id: str
    threshold: Decimal | None
    status: Literal["completed", "rejected", "failed"]
    metrics: Metrics | None
    reason: str | None


@dataclass(frozen=True)
class MovingAverageTrial(Trial):
    periods: MovingAverage


@dataclass(frozen=True)
class Comparison:
    scenario: str
    strategy: Trial
    benchmark: Trial


@dataclass(frozen=True)
class FoldReport:
    window: Fold
    training_opened_at: datetime
    training_closed_at: datetime
    validation_opened_at: datetime
    validation_closed_at: datetime
    trials: tuple[Trial, ...]
    selected: Decimal | None
    validation: tuple[Comparison, ...]


@dataclass(frozen=True)
class MovingAverageFold(FoldReport):
    selected_periods: MovingAverage | None


@dataclass(frozen=True)
class ExperimentReport:
    schema_version: int
    experiment_id: str
    identity: Identity
    research_closed_at: datetime
    replays: int
    planned_replays: int
    planned_bar_work: int
    folds: tuple[FoldReport, ...]
    compounded_net_return: Decimal | None
    compounded_benchmark_return: Decimal | None
    proposed_threshold: Decimal | None


@dataclass(frozen=True)
class MovingAverageReport(ExperimentReport):
    proposed_periods: MovingAverage | None


class ExperimentCancelledError(Exception):
    pass


def digest(value: object) -> str:
    return sha256(encode_json(value).encode()).hexdigest()


def identify(
    data_sha256: str, instrument: str, source_format: SourceFormat, spec: ExperimentSpec
) -> Identity:
    return Identity(
        MOVING_PROTOCOL if isinstance(spec, MovingAverageExperimentSpec) else PROTOCOL,
        MODEL_VERSION,
        spec.parameters.strategy.version,
        spec.parameters.costs.version,
        BuyAndHold.version,
        data_sha256,
        instrument,
        source_format,
        spec,
    )


def plan_folds(count: int, plan: WindowPlan) -> tuple[Fold, ...]:
    first = plan.warmup_bars
    width = plan.training_bars + plan.gap_bars + plan.test_bars
    folds = []
    for start in range(first, count - width + 1, plan.test_bars):
        train_end = start + plan.training_bars
        test_start = train_end + plan.gap_bars
        folds.append(
            Fold(
                Window(start, train_end, start - plan.warmup_bars),
                Window(test_start, test_start + plan.test_bars, test_start - plan.warmup_bars),
            )
        )
    if len(folds) < 2:
        raise ValueError("Walk-forward requires at least two complete validation windows")
    return tuple(folds)


def check_budget(count: int, spec: ExperimentSpec) -> tuple[tuple[Fold, ...], int, int]:
    folds = plan_folds(count, spec.windows)
    candidates = len(spec.candidates)
    comparisons = 2 * (1 + len(spec.stress))
    planned = len(folds) * (candidates + comparisons)
    work = len(folds) * (
        candidates * (spec.windows.training_bars + spec.windows.warmup_bars)
        + comparisons * (spec.windows.test_bars + spec.windows.warmup_bars)
    )
    if planned > spec.budget.max_replays or work > spec.budget.max_bar_work:
        raise ValueError(f"Experiment exceeds its budget of replays or bars ({planned}, {work})")
    return folds, planned, work


def run_experiment(
    raw: bytes,
    instrument: str,
    source_format: SourceFormat,
    spec: ExperimentSpec,
    *,
    checkpoint: Callable[[], None] | None = None,
) -> ExperimentReport:
    dataset = load_hourly(raw, instrument, source_format)
    identity = identify(sha256(raw).hexdigest(), instrument, source_format, spec)
    return run_normalized_experiment(dataset, identity, checkpoint=checkpoint)


def run_normalized_experiment(
    dataset: Dataset,
    identity: Identity,
    *,
    checkpoint: Callable[[], None] | None = None,
) -> ExperimentReport:
    spec = identity.specification
    folds, planned, work = check_budget(len(dataset.candles), spec)
    with localcontext(Context(prec=34)):
        reports = tuple(_fold(dataset.candles, fold, spec, checkpoint) for fold in folds)
        strategy, benchmark, proposal = _aggregate(reports, spec)
    report = ExperimentReport(
        1,
        digest(asdict(identity)),
        identity,
        dataset.candles[-1].closed_at,
        sum(len(report.trials) + 2 * len(report.validation) for report in reports),
        planned,
        work,
        reports,
        strategy,
        benchmark,
        proposal if isinstance(proposal, Decimal) else None,
    )
    if isinstance(spec, MovingAverageExperimentSpec):
        return MovingAverageReport(
            **vars(report),
            proposed_periods=proposal if isinstance(proposal, MovingAverage) else None,
        )
    return report


def _fold(
    candles: Sequence[Candle],
    fold: Fold,
    spec: ExperimentSpec,
    checkpoint: Callable[[], None] | None,
) -> FoldReport:
    training = _window(candles, fold.training)
    trials = []
    base = CostScenario("base", Decimal(1))
    for candidate in spec.candidates:
        trial = score(training, spec.parameters, candidate, base)
        if checkpoint is not None:
            checkpoint()
        metrics = trial.metrics
        if metrics is not None and (
            metrics.fills < spec.rules.minimum_fills
            or metrics.max_drawdown > spec.rules.maximum_drawdown
            or metrics.rejected_orders
        ):
            trial = replace(trial, status="rejected", reason="training_constraints")
        trials.append(trial)
    ranking = sorted(
        (trial for trial in trials if trial.status == "completed"),
        key=_rank,
    )
    bounds = (
        candles[fold.training.start].opened_at,
        candles[fold.training.stop - 1].closed_at,
        candles[fold.validation.start].opened_at,
        candles[fold.validation.stop - 1].closed_at,
    )
    selected = _candidate(ranking[0]) if ranking else None
    comparisons = []
    if selected is not None:
        validation = _window(candles, fold.validation)
        for scenario in (base, *spec.stress):
            trial = score(validation, spec.parameters, selected, scenario)
            if checkpoint is not None:
                checkpoint()
            benchmark = score(validation, spec.parameters, None, scenario)
            if checkpoint is not None:
                checkpoint()
            comparisons.append(Comparison(scenario.name, trial, benchmark))
    if isinstance(spec, MovingAverageExperimentSpec):
        periods = selected if isinstance(selected, MovingAverage) else None
        return MovingAverageFold(fold, *bounds, tuple(trials), None, tuple(comparisons), periods)
    threshold = selected if isinstance(selected, Decimal) else None
    return FoldReport(fold, *bounds, tuple(trials), threshold, tuple(comparisons))


@dataclass(frozen=True)
class CandleWindow:
    warmup: Sequence[Candle]
    scored: Sequence[Candle]
    fingerprint: str


def _window(candles: Sequence[Candle], window: Window) -> CandleWindow:
    warmup = candles[window.warmup_start : window.start]
    scored = candles[window.start : window.stop]
    fingerprint = digest(
        {
            "warmup": [asdict(candle) for candle in warmup],
            "scored": [asdict(candle) for candle in scored],
        }
    )
    return CandleWindow(warmup, scored, fingerprint)


def score(
    window: CandleWindow,
    parameters: Parameters,
    candidate: Candidate | None,
    scenario: CostScenario,
) -> Trial:
    threshold = candidate if isinstance(candidate, Decimal) else None
    trial_id = digest(
        {
            "protocol": MOVING_PROTOCOL
            if isinstance(parameters.strategy, MovingAverage)
            else PROTOCOL,
            "simulator": MODEL_VERSION,
            "strategy_version": parameters.strategy.version
            if candidate is not None
            else BuyAndHold.version,
            "cost_model_version": parameters.costs.version,
            "window": window.fingerprint,
            "parameters": asdict(parameters),
            "threshold": threshold,
            **({"periods": asdict(candidate)} if isinstance(candidate, MovingAverage) else {}),
            "scenario": asdict(scenario),
        }
    )
    try:
        costs = replace(
            parameters.costs,
            **{
                name: value * scenario.multiplier
                for name, value in asdict(parameters.costs).items()
            },
        )
        strategy: Strategy
        if isinstance(candidate, MovingAverage):
            strategy = candidate.start()
        else:
            strategy = CloseThreshold(threshold) if threshold is not None else BuyAndHold()
        result = run_backtest(
            window.scored,
            strategy,
            costs,
            initial_cash=parameters.initial_cash,
            order_quantity=parameters.order_quantity,
            warmup=window.warmup,
        )
        metrics = summarize(result, window.scored, parameters.initial_cash)
    except (ValueError, DecimalException):
        trial = Trial(trial_id, threshold, "failed", None, "simulation_error")
    else:
        if candidate is None and (metrics.rejected_orders or not metrics.fills):
            trial = Trial(trial_id, threshold, "rejected", metrics, "benchmark_entry_unavailable")
        else:
            trial = Trial(trial_id, threshold, "completed", metrics, None)
    if isinstance(candidate, MovingAverage):
        return MovingAverageTrial(**vars(trial), periods=candidate)
    return trial


def _candidate(trial: Trial) -> Candidate | None:
    return trial.periods if isinstance(trial, MovingAverageTrial) else trial.threshold


def _rank(trial: Trial) -> tuple[Decimal, Decimal, Decimal, int]:
    assert trial.metrics is not None
    candidate = _candidate(trial)
    assert candidate is not None
    tie = (
        (Decimal(candidate.fast_period), candidate.slow_period)
        if isinstance(candidate, MovingAverage)
        else (candidate, 0)
    )
    return -trial.metrics.net_return, trial.metrics.max_drawdown, *tie


def _aggregate(
    reports: Sequence[FoldReport],
    spec: ExperimentSpec,
) -> tuple[Decimal | None, Decimal | None, Candidate | None]:
    strategy_return = benchmark_return = Decimal(1)
    eligible = True
    for fold in reports:
        if not fold.validation:
            return None, None, None
        base = fold.validation[0]
        if (
            base.strategy.metrics is None
            or base.benchmark.metrics is None
            or base.benchmark.status != "completed"
        ):
            return None, None, None
        strategy_return *= 1 + base.strategy.metrics.net_return
        benchmark_return *= 1 + base.benchmark.metrics.net_return
        for comparison in fold.validation:
            metrics = comparison.strategy.metrics
            eligible &= (
                metrics is not None
                and comparison.benchmark.status == "completed"
                and metrics.fills >= spec.rules.minimum_fills
                and metrics.max_drawdown <= spec.rules.maximum_drawdown
                and metrics.rejected_orders == 0
                and metrics.net_return > 0
            )
    strategy = strategy_return - 1
    benchmark = benchmark_return - 1
    last = reports[-1]
    proposal = None
    if eligible and strategy > benchmark and strategy > 0:
        proposal = last.selected_periods if isinstance(last, MovingAverageFold) else last.selected
    return strategy, benchmark, proposal
