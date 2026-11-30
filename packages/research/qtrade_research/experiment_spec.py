from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, localcontext

from qtrade_research.backtest import Parameters, validate_parameters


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
class Budget:
    max_replays: int
    max_bar_work: int


@dataclass(frozen=True)
class CostScenario:
    name: str
    multiplier: Decimal


@dataclass(frozen=True)
class ExperimentSpec:
    parameters: Parameters
    thresholds: tuple[Decimal, ...]
    windows: WindowPlan
    rules: Rules
    budget: Budget
    stress: tuple[CostScenario, ...]


def parse_experiment(value: object) -> ExperimentSpec:
    fields = _fields(value, {"parameters", "thresholds", "windows", "rules", "budget", "stress"})
    window = _fields(fields["windows"], {"training_bars", "test_bars", "gap_bars", "warmup_bars"})
    rules = _fields(fields["rules"], {"minimum_fills", "maximum_drawdown"})
    budget = _fields(fields["budget"], {"max_replays", "max_bar_work"})
    thresholds = fields["thresholds"]
    if not isinstance(thresholds, list) or not 1 <= len(thresholds) <= 100:
        raise ValueError("Enter between 1 and 100 thresholds")
    grid = sorted(
        {_decimal(threshold, "threshold", Decimal("0.00000001")) for threshold in thresholds}
    )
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

    return ExperimentSpec(
        validate_parameters(fields["parameters"]),
        tuple(grid),
        WindowPlan(
            _integer(window["training_bars"], "training_bars", 2),
            _integer(window["test_bars"], "test_bars", 2),
            _integer(window["gap_bars"], "gap_bars", 0),
            _integer(window["warmup_bars"], "warmup_bars", 0),
        ),
        Rules(
            _integer(rules["minimum_fills"], "minimum_fills", 1),
            _decimal(rules["maximum_drawdown"], "maximum_drawdown", Decimal(0), Decimal(1)),
        ),
        Budget(
            _integer(budget["max_replays"], "max_replays", 1, 10_000),
            _integer(budget["max_bar_work"], "max_bar_work", 1, 10_000_000),
        ),
        tuple(sorted(scenarios, key=lambda scenario: scenario.name)),
    )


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
