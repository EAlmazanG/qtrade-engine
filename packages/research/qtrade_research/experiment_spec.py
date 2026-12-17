from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, localcontext

from qtrade_engine.moving_average import MAX_AVERAGE_PERIOD, MovingAverage

from qtrade_research.backtest import Parameters, validate_parameters
from qtrade_research.block_bootstrap import MINIMUM_FOLDS


@dataclass(frozen=True)
class WindowPlan:
    training_bars: int
    test_bars: int
    gap_bars: int
    warmup_bars: int


@dataclass(frozen=True)
class Rules:
    minimum_fills: int
    maximum_drawdown: Decimal


@dataclass(frozen=True)
class AggregateRules(Rules):
    validation_minimum_folds: int
    validation_minimum_fills: int
    validation_minimum_excess_folds: int
    final_minimum_bars: int
    final_minimum_fills: int


@dataclass(frozen=True)
class UncertaintyRules(AggregateRules):
    validation_minimum_excess_lower_95: Decimal


@dataclass(frozen=True)
class Budget:
    max_replays: int
    max_bar_work: int


@dataclass(frozen=True)
class CostScenario:
    name: str
    multiplier: Decimal


Candidate = Decimal | MovingAverage


@dataclass(frozen=True)
class ExperimentSpec:
    parameters: Parameters
    thresholds: tuple[Decimal, ...]
    windows: WindowPlan
    rules: Rules
    budget: Budget
    stress: tuple[CostScenario, ...]

    @property
    def candidates(self) -> tuple[Candidate, ...]:
        return self.thresholds


@dataclass(frozen=True)
class MovingAverageExperimentSpec(ExperimentSpec):
    period_grid: tuple[MovingAverage, ...]

    @property
    def candidates(self) -> tuple[Candidate, ...]:
        return self.period_grid


def parse_experiment(value: object) -> ExperimentSpec:
    moving = isinstance(value, dict) and "period_grid" in value
    selection = "period_grid" if moving else "thresholds"
    fields = _fields(value, {"parameters", selection, "windows", "rules", "budget", "stress"})
    window = _fields(fields["windows"], {"training_bars", "test_bars", "gap_bars", "warmup_bars"})
    limits = parse_rules(fields["rules"])
    budget = _fields(fields["budget"], {"max_replays", "max_bar_work"})
    grid = fields[selection]
    if not isinstance(grid, list) or not 1 <= len(grid) <= 100:
        raise ValueError(f"Enter between 1 and 100 values in {selection}")
    stress = fields["stress"]
    if not isinstance(stress, list) or not 1 <= len(stress) <= 5:
        raise ValueError("Enter between 1 and 5 stress scenarios")
    scenarios = []
    for item in stress:
        scenario = _fields(item, {"name", "multiplier"})
        name = scenario["name"]
        if (
            not isinstance(name, str)
            or not name.isascii()
            or not name.isidentifier()
            or name == "base"
        ):
            raise ValueError("Stress names must be ASCII identifiers distinct from base")
        multiplier = _decimal(scenario["multiplier"], "stress multiplier", Decimal(1), Decimal(20))
        scenarios.append(CostScenario(name, multiplier))
    if len({scenario.name for scenario in scenarios}) != len(scenarios):
        raise ValueError("Stress names must be unique")

    windows = WindowPlan(
        _integer(window["training_bars"], "training_bars", 2),
        _integer(window["test_bars"], "test_bars", 2),
        _integer(window["gap_bars"], "gap_bars", 0),
        _integer(window["warmup_bars"], "warmup_bars", 0),
    )
    work = Budget(
        _integer(budget["max_replays"], "max_replays", 1, 10_000),
        _integer(budget["max_bar_work"], "max_bar_work", 1, 10_000_000),
    )
    ordered_stress = tuple(sorted(scenarios, key=lambda scenario: scenario.name))
    if moving:
        periods = tuple(
            sorted(
                {_periods(item) for item in grid},
                key=lambda item: (item.fast_period, item.slow_period),
            )
        )
        if windows.warmup_bars < max(item.slow_period for item in periods) - 1:
            raise ValueError("Warm-up must cover the longest slow period minus one bar")
        shared = _fields(fields["parameters"], {"initial_cash", "order_quantity", "costs"})
        parameters = validate_parameters(
            {
                **shared,
                "fast_period": str(periods[0].fast_period),
                "slow_period": str(periods[0].slow_period),
            },
            "moving-average",
        )
        return MovingAverageExperimentSpec(
            parameters, (), windows, limits, work, ordered_stress, periods
        )
    thresholds = tuple(
        sorted({_decimal(threshold, "threshold", Decimal("0.00000001")) for threshold in grid})
    )
    return ExperimentSpec(
        validate_parameters(fields["parameters"]), thresholds, windows, limits, work, ordered_stress
    )


def _periods(value: object) -> MovingAverage:
    item = _fields(value, {"fast_period", "slow_period"})
    return MovingAverage(
        _integer(item["fast_period"], "fast_period", 1, MAX_AVERAGE_PERIOD),
        _integer(item["slow_period"], "slow_period", 2, MAX_AVERAGE_PERIOD),
    )


def parse_rules(value: object) -> Rules:
    basic = {"minimum_fills", "maximum_drawdown"}
    aggregate = {
        "validation_minimum_folds",
        "validation_minimum_fills",
        "validation_minimum_excess_folds",
        "final_minimum_bars",
        "final_minimum_fills",
    }
    lower_bound = "validation_minimum_excess_lower_95"
    uncertainty = isinstance(value, dict) and lower_bound in value
    extended = isinstance(value, dict) and bool(value.keys() & (aggregate | {lower_bound}))
    expected = basic | aggregate if extended else basic
    rules = _fields(value, expected | {lower_bound} if uncertainty else expected)
    fills = _integer(rules["minimum_fills"], "minimum_fills", 1)
    drawdown = _decimal(rules["maximum_drawdown"], "maximum_drawdown", Decimal(0), Decimal(1))
    if not extended:
        return Rules(fills, drawdown)
    aggregate_values = (
        fills,
        drawdown,
        _integer(
            rules["validation_minimum_folds"],
            "validation_minimum_folds",
            MINIMUM_FOLDS if uncertainty else 2,
        ),
        _integer(rules["validation_minimum_fills"], "validation_minimum_fills", 1),
        _integer(rules["validation_minimum_excess_folds"], "validation_minimum_excess_folds", 1),
        _integer(rules["final_minimum_bars"], "final_minimum_bars", 2),
        _integer(rules["final_minimum_fills"], "final_minimum_fills", 1),
    )
    if uncertainty:
        return UncertaintyRules(
            *aggregate_values, _decimal(rules[lower_bound], lower_bound, Decimal(0))
        )
    return AggregateRules(*aggregate_values)


def _fields(value: object, expected: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != expected:
        raise ValueError(f"Expected fields: {', '.join(sorted(expected))}")
    return {key: value[key] for key in expected}


def _integer(value: object, name: str, minimum: int, maximum: int = 1_000_000) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
    return value


def _decimal(
    value: object,
    name: str,
    minimum: Decimal,
    maximum: Decimal = Decimal("1000000000000"),
) -> Decimal:
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError(f"{name} must be a decimal string")
    try:
        number = Decimal(value)
    except DecimalException as error:
        raise ValueError(f"{name} must be a valid decimal") from error
    if not number.is_finite() or not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    if number and number.adjusted() < -18:
        raise ValueError(f"{name} is below the supported precision")
    with localcontext(Context(prec=64)):
        return Decimal(format(number.normalize(), "f")) if number else Decimal(0)
