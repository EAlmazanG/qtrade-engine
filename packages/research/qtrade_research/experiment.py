from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from decimal import Context, Decimal, DecimalException, localcontext
from hashlib import sha256
from typing import Literal

from qtrade_adapters.kraken import Dataset, load_hourly
from qtrade_engine.backtest import Candle, CloseThreshold, Strategy, run_backtest
from qtrade_engine.equity_replay import EquitySession, replay_equity
from qtrade_engine.moving_average import MovingAverage

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_DAILY_MODEL,
    EQUITY_FORMAT,
    EQUITY_MODEL_VERSION,
    EQUITY_SERIES_FORMAT,
    MODEL_VERSION,
    Parameters,
    ResearchSourceFormat,
    encode_json,
    load_equity_history,
    validate_cost_source,
)
from qtrade_research.block_bootstrap import paired_intervals
from qtrade_research.experiment_metrics import BuyAndHold, Metrics, summarize
from qtrade_research.experiment_spec import (
    AggregateRules,
    Candidate,
    CostScenario,
    ExperimentSpec,
    MovingAverageExperimentSpec,
    Rules,
    Scenario,
    UncertaintyRules,
    WindowPlan,
    stress_duplicates,
)
from qtrade_research.strategy_schema import MOVING, THRESHOLD, start_strategy

PROTOCOL = THRESHOLD.hourly
MOVING_PROTOCOL = MOVING.hourly
EQUITY_PROTOCOL = THRESHOLD.equity_minute
EQUITY_MOVING_PROTOCOL = MOVING.equity_minute
DAILY_PROTOCOL = THRESHOLD.equity_daily
DAILY_MOVING_PROTOCOL = MOVING.equity_daily
AGGREGATE_SUFFIX = "-aggregate-v1"
UNCERTAINTY_SUFFIX = "-aggregate-uncertainty-v1"


@dataclass(frozen=True)
class Identity:
    protocol: str
    simulator: str
    strategy_version: int
    cost_model_version: int
    benchmark_version: int
    data_sha256: str
    instrument: str
    source_format: ResearchSourceFormat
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
class Failure:
    code: str
    actual: Decimal | int | None = None
    limit: Decimal | int | None = None
    scenario: str | None = None
    block_length: int | None = None
    upper_95: Decimal | None = None


@dataclass(frozen=True)
class WindowChecks:
    window: int
    training: dict[str, tuple[Failure, ...]]
    validation: dict[str, tuple[Failure, ...]]


@dataclass(frozen=True)
class Decision:
    windows: tuple[WindowChecks, ...]
    failures: tuple[Failure, ...]
    version: int = 1


@dataclass(frozen=True)
class StressDecision(Decision):
    duplicate_scenarios: dict[str, str] = field(default_factory=dict)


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
    decision: Decision


@dataclass(frozen=True)
class MovingAverageReport(ExperimentReport):
    proposed_periods: MovingAverage | None


class ExperimentCancelledError(Exception):
    pass


def digest(value: object) -> str:
    return sha256(encode_json(value).encode()).hexdigest()


def identify(
    data_sha256: str, instrument: str, source_format: ResearchSourceFormat, spec: ExperimentSpec
) -> Identity:
    validate_cost_source(spec.parameters, source_format)
    equity = source_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT)
    return Identity(
        protocol_version(
            equity,
            isinstance(spec, MovingAverageExperimentSpec),
            spec.rules,
            daily=source_format == EQUITY_DAILY_FORMAT,
        ),
        EQUITY_DAILY_MODEL
        if source_format == EQUITY_DAILY_FORMAT
        else EQUITY_MODEL_VERSION
        if equity
        else MODEL_VERSION,
        spec.parameters.strategy.version,
        spec.parameters.costs.version,
        BuyAndHold.version,
        data_sha256,
        instrument,
        source_format,
        spec,
    )


def protocol_version(
    equity: bool, moving: bool, rules: Rules | None = None, *, daily: bool = False
) -> str:
    spec = MOVING if moving else THRESHOLD
    protocol = spec.equity_daily if daily else spec.equity_minute if equity else spec.hourly
    if isinstance(rules, UncertaintyRules):
        return protocol + UNCERTAINTY_SUFFIX
    return protocol + AGGREGATE_SUFFIX if isinstance(rules, AggregateRules) else protocol


def base_protocol(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return value.removesuffix(UNCERTAINTY_SUFFIX).removesuffix(AGGREGATE_SUFFIX)


def _fold_starts(count: int, plan: WindowPlan) -> range:
    width = plan.training_bars + plan.gap_bars + plan.test_bars
    starts = range(plan.warmup_bars, count - width + 1, plan.test_bars)
    if len(starts) < 2:
        raise ValueError("Walk-forward requires at least two complete validation windows")
    return starts


def plan_folds(count: int, plan: WindowPlan) -> tuple[Fold, ...]:
    folds = []
    for start in _fold_starts(count, plan):
        train_end = start + plan.training_bars
        test_start = train_end + plan.gap_bars
        folds.append(
            Fold(
                Window(start, train_end, start - plan.warmup_bars),
                Window(test_start, test_start + plan.test_bars, test_start - plan.warmup_bars),
            )
        )
    return tuple(folds)


def check_budget(count: int, spec: ExperimentSpec) -> tuple[tuple[Fold, ...], int, int]:
    fold_count = len(_fold_starts(count, spec.windows))
    candidates = len(spec.candidates)
    comparisons = 2 * (1 + len(spec.stress))
    planned = fold_count * (candidates + comparisons)
    work = fold_count * (
        candidates * (spec.windows.training_bars + spec.windows.warmup_bars)
        + comparisons * (spec.windows.test_bars + spec.windows.warmup_bars)
    )
    if planned > spec.budget.max_replays or work > spec.budget.max_bar_work:
        raise ValueError(f"Experiment exceeds its budget of replays or bars ({planned}, {work})")
    return plan_folds(count, spec.windows), planned, work


def run_experiment(
    raw: bytes,
    instrument: str,
    source_format: ResearchSourceFormat,
    spec: ExperimentSpec,
    *,
    checkpoint: Callable[[], None] | None = None,
    workers: int = 1,
    poll: Callable[[], None] | None = None,
) -> ExperimentReport:
    identity = identify(sha256(raw).hexdigest(), instrument, source_format, spec)
    if (
        source_format == EQUITY_FORMAT
        or source_format == EQUITY_SERIES_FORMAT
        or source_format == EQUITY_DAILY_FORMAT
    ):
        sessions = load_equity_history(raw, instrument, source_format)
        return run_equity_experiment(
            sessions, identity, checkpoint=checkpoint, workers=workers, poll=poll
        )
    dataset = load_hourly(raw, instrument, source_format)
    return run_normalized_experiment(
        dataset, identity, checkpoint=checkpoint, workers=workers, poll=poll
    )


def run_normalized_experiment(
    dataset: Dataset,
    identity: Identity,
    *,
    checkpoint: Callable[[], None] | None = None,
    workers: int = 1,
    poll: Callable[[], None] | None = None,
) -> ExperimentReport:
    return _run_walk_forward(
        dataset.candles,
        identity,
        lambda window: candle_window(dataset.candles, window),
        checkpoint,
        workers,
        poll,
    )


def run_equity_experiment(
    sessions: tuple[EquitySession, ...],
    identity: Identity,
    *,
    checkpoint: Callable[[], None] | None = None,
    workers: int = 1,
    poll: Callable[[], None] | None = None,
) -> ExperimentReport:
    quantity = identity.specification.parameters.order_quantity
    if quantity != quantity.to_integral_value():
        raise ValueError("Equity experiments require a whole-share order quantity")
    candles = tuple(candle for session in sessions for candle in session.candles)
    return _run_walk_forward(
        candles,
        identity,
        lambda window: equity_window(
            sessions, window, daily=identity.source_format == EQUITY_DAILY_FORMAT
        ),
        checkpoint,
        workers,
        poll,
    )


def _run_walk_forward(
    candles: Sequence[Candle],
    identity: Identity,
    read_window: Callable[[Window], CandleWindow],
    checkpoint: Callable[[], None] | None,
    workers: int,
    poll: Callable[[], None] | None,
) -> ExperimentReport:
    from qtrade_research.parallel import parallel_folds, worker_count

    spec = identity.specification
    folds, planned, work = check_budget(len(candles), spec)
    with localcontext(Context(prec=34)):
        count = worker_count(workers, spec, len(folds), work)
        if count > 1:
            reports = parallel_folds(folds, spec, read_window, count, checkpoint, poll)
        else:
            reports = tuple(_fold(candles, fold, spec, read_window, checkpoint) for fold in folds)
        strategy, benchmark, proposal, decision = _aggregate(reports, spec)
        if duplicates := stress_duplicates(spec):
            decision = StressDecision(
                decision.windows, decision.failures, duplicate_scenarios=duplicates
            )
    report = ExperimentReport(
        1,
        digest(asdict(identity)),
        identity,
        candles[-1].closed_at,
        sum(len(report.trials) + 2 * len(report.validation) for report in reports),
        planned,
        work,
        reports,
        strategy,
        benchmark,
        proposal if isinstance(proposal, Decimal) else None,
        decision,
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
    read_window: Callable[[Window], CandleWindow],
    checkpoint: Callable[[], None] | None,
) -> FoldReport:
    return _score_fold(
        fold,
        spec,
        read_window(fold.training),
        lambda: read_window(fold.validation),
        candles[fold.validation.start].opened_at,
        candles[fold.validation.stop - 1].closed_at,
        checkpoint,
    )


def _score_fold(
    fold: Fold,
    spec: ExperimentSpec,
    training: CandleWindow,
    read_validation: Callable[[], CandleWindow],
    opened: datetime,
    closed: datetime,
    checkpoint: Callable[[], None] | None,
) -> FoldReport:
    trials = []
    base = CostScenario("base", Decimal(1))
    for candidate in spec.candidates:
        trial = score(training, spec.parameters, candidate, base)
        if checkpoint is not None:
            checkpoint()
        metrics = trial.metrics
        if metrics is not None and _constraints(metrics, spec.rules, training=True):
            trial = replace(trial, status="rejected", reason="training_constraints")
        trials.append(trial)
    ranking = sorted(
        (trial for trial in trials if trial.status == "completed"),
        key=_rank,
    )
    bounds = (
        training.scored[0].opened_at,
        training.scored[-1].closed_at,
        opened,
        closed,
    )
    selected = _candidate(ranking[0]) if ranking else None
    comparisons = []
    if selected is not None:
        validation = read_validation()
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


def _window_digest(
    scored: Sequence[object], warmup: Sequence[object], *, sessions: bool = False
) -> str:
    # Preserve sorted compact JSON without materializing both arrays as a single string.
    checksum = sha256()
    suffix = "_sessions" if sessions else ""
    for prefix, values in (('{"scored', scored), (',"warmup', warmup)):
        checksum.update((prefix + suffix + '":[').encode())
        for offset in range(0, len(values), 2048):
            if offset:
                checksum.update(b",")
            checksum.update(encode_json(values[offset : offset + 2048])[1:-1].encode())
        checksum.update(b"]")
    checksum.update(b"}")
    return checksum.hexdigest()


def candle_window(candles: Sequence[Candle], window: Window) -> CandleWindow:
    warmup = candles[window.warmup_start : window.start]
    scored = candles[window.start : window.stop]
    fingerprint = _window_digest(scored, warmup)
    return CandleWindow(warmup, scored, fingerprint)


@dataclass(frozen=True)
class EquityWindow(CandleWindow):
    warmup_sessions: tuple[EquitySession, ...]
    scored_sessions: tuple[EquitySession, ...]
    daily: bool = False


def equity_window(
    sessions: Sequence[EquitySession], window: Window, *, daily: bool = False
) -> EquityWindow:
    warmup: list[EquitySession] = []
    scored: list[EquitySession] = []
    start = window.warmup_start if daily else 0
    relevant = sessions[start : window.stop] if daily else sessions
    for session in relevant:
        end = start + len(session.candles)
        for collections, first, last in (
            (warmup, window.warmup_start, window.start),
            (scored, window.start, window.stop),
        ):
            left, right = max(first, start), min(last, end)
            if left == start and right == end:
                collections.append(session)
            elif left < right:
                collections.append(
                    replace(
                        session,
                        candles=session.candles[left - start : right - start],
                        split=session.split if left == start else None,
                        dividends=session.dividends if left == start else (),
                    )
                )
        start = end
        if start >= window.stop:
            break
    return EquityWindow(
        tuple(candle for session in warmup for candle in session.candles),
        tuple(candle for session in scored for candle in session.candles),
        _window_digest(scored, warmup, sessions=True),
        tuple(warmup),
        tuple(scored),
        daily,
    )


def score(
    window: CandleWindow,
    parameters: Parameters,
    candidate: Candidate | None,
    scenario: Scenario,
) -> Trial:
    equity = isinstance(window, EquityWindow)
    daily = isinstance(window, EquityWindow) and window.daily
    threshold = candidate if isinstance(candidate, Decimal) else None
    trial_id = digest(
        {
            "protocol": protocol_version(
                equity, isinstance(parameters.strategy, MovingAverage), daily=daily
            ),
            "simulator": EQUITY_DAILY_MODEL
            if daily
            else EQUITY_MODEL_VERSION
            if equity
            else MODEL_VERSION,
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
        costs = scenario.apply(parameters.costs)
        strategy: Strategy
        if isinstance(candidate, MovingAverage):
            strategy = start_strategy(candidate)
        else:
            strategy = CloseThreshold(threshold) if threshold is not None else BuyAndHold()
        if isinstance(window, EquityWindow):
            result = replay_equity(
                window.scored_sessions,
                strategy,
                costs,
                initial_cash=parameters.initial_cash,
                order_quantity=parameters.order_quantity,
                warmup=window.warmup_sessions,
            )
        else:
            result = run_backtest(
                window.scored,
                strategy,
                costs,
                initial_cash=parameters.initial_cash,
                order_quantity=parameters.order_quantity,
                warmup=window.warmup,
            )
        metrics = summarize(
            result, window.scored, replace(parameters, costs=costs), hourly=not equity
        )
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


def _constraints(metrics: Metrics, rules: Rules, *, training: bool) -> list[Failure]:
    issues = []
    strict = not isinstance(rules, AggregateRules)
    if (training or strict) and metrics.fills < rules.minimum_fills:
        issues.append(Failure("fills", metrics.fills, rules.minimum_fills))
    if metrics.max_drawdown > rules.maximum_drawdown:
        issues.append(Failure("drawdown", metrics.max_drawdown, rules.maximum_drawdown))
    if metrics.rejected_orders:
        issues.append(Failure("orders", metrics.rejected_orders, 0))
    if not training and strict and metrics.net_return <= 0:
        issues.append(Failure("return", metrics.net_return, 0))
    return issues


def _window_checks(fold: FoldReport, number: int, rules: Rules) -> WindowChecks:
    training: dict[str, tuple[Failure, ...]] = {}
    winner = fold.selected_periods if isinstance(fold, MovingAverageFold) else fold.selected
    best = next((trial.metrics for trial in fold.trials if _candidate(trial) == winner), None)
    for trial in fold.trials:
        if trial.metrics is None:
            training[trial.id] = (Failure("simulation"),)
        elif trial.status == "rejected":
            training[trial.id] = tuple(_constraints(trial.metrics, rules, training=True))
        elif best and trial.metrics.net_return == best.net_return and _candidate(trial) != winner:
            training[trial.id] = (Failure("tie"),)
    validation = {}
    for pair in fold.validation:
        metrics = pair.strategy.metrics
        issues = (
            _constraints(metrics, rules, training=False)
            if metrics is not None and pair.strategy.status == "completed"
            else [Failure("simulation")]
        )
        if pair.benchmark.status != "completed" or pair.benchmark.metrics is None:
            issues.append(Failure("benchmark"))
        validation[pair.scenario] = tuple(issues)
    return WindowChecks(number, training, validation)


def _aggregate(
    reports: Sequence[FoldReport], spec: ExperimentSpec
) -> tuple[Decimal | None, Decimal | None, Candidate | None, Decision]:
    rules = spec.rules
    windows = tuple(_window_checks(fold, i, rules) for i, fold in enumerate(reports, 1))
    failures: list[Failure] = []
    missing = sum(not fold.validation for fold in reports)
    if missing:
        failures.append(Failure("missing", missing, len(reports)))
    if isinstance(rules, AggregateRules) and len(reports) < rules.validation_minimum_folds:
        failures.append(Failure("windows", len(reports), rules.validation_minimum_folds))
    scenarios = ("base", *(item.name for item in spec.stress))
    eligible = all(check.validation and not any(check.validation.values()) for check in windows)
    base_strategy = base_benchmark = None
    for index, name in enumerate(scenarios):
        if index and not isinstance(rules, AggregateRules):
            break
        strategy_return = benchmark_return = Decimal(1)
        fills = excess_folds = 0
        differences: list[Decimal] = []
        for fold in reports:
            if len(fold.validation) != len(scenarios) or fold.validation[index].scenario != name:
                return base_strategy, base_benchmark, None, Decision(windows, tuple(failures))
            comparison = fold.validation[index]
            strategy, benchmark = comparison.strategy.metrics, comparison.benchmark.metrics
            if (
                strategy is None
                or benchmark is None
                or comparison.strategy.status != "completed"
                or comparison.benchmark.status != "completed"
            ):
                return base_strategy, base_benchmark, None, Decision(windows, tuple(failures))
            fills += strategy.fills
            excess_folds += int(strategy.net_return > benchmark.net_return)
            if isinstance(rules, UncertaintyRules):
                differences.append(strategy.net_return - benchmark.net_return)
            strategy_return *= 1 + strategy.net_return
            benchmark_return *= 1 + benchmark.net_return
        net, baseline = strategy_return - 1, benchmark_return - 1
        if index == 0:
            base_strategy, base_benchmark = net, baseline
        if isinstance(rules, AggregateRules):
            if fills < rules.validation_minimum_fills:
                failures.append(Failure("fills", fills, rules.validation_minimum_fills, name))
            if excess_folds < rules.validation_minimum_excess_folds:
                failures.append(
                    Failure("wins", excess_folds, rules.validation_minimum_excess_folds, name)
                )
        positive = strategy_return > 1 if isinstance(rules, AggregateRules) else net > 0
        beats = (
            strategy_return > benchmark_return
            if isinstance(rules, AggregateRules)
            else net > baseline
        )
        if not positive:
            failures.append(Failure("compound", net, 0, name))
        if not beats:
            failures.append(Failure("excess", net, baseline, name))
        if eligible and not failures and isinstance(rules, UncertaintyRules):
            for interval in paired_intervals(differences):
                lower = interval["lower_95"]
                if lower <= rules.validation_minimum_excess_lower_95:
                    failures.append(
                        Failure(
                            "lower",
                            lower,
                            rules.validation_minimum_excess_lower_95,
                            name,
                            interval["block_length"],
                            interval["upper_95"],
                        )
                    )
    last = reports[-1]
    proposal = last.selected_periods if isinstance(last, MovingAverageFold) else last.selected
    return (
        base_strategy,
        base_benchmark,
        proposal if eligible and not failures else None,
        Decision(windows, tuple(failures)),
    )
