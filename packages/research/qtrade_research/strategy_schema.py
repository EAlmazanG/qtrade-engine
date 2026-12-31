from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from typing import Literal, TypedDict

from qtrade_engine.backtest import CloseThreshold, Strategy
from qtrade_engine.moving_average import MAX_AVERAGE_PERIOD, MovingAverage

StrategyId = Literal["close-threshold", "moving-average"]
StrategyModel = CloseThreshold | MovingAverage
FieldSpec = tuple[str, str, str, str, bool]


class ParameterValidationError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)


def decimal_parameter(value: object, name: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, str):
        raise ParameterValidationError(name, "Enter a decimal string")
    try:
        number = Decimal(value)
    except DecimalException as error:
        raise ParameterValidationError(name, "Enter a valid decimal") from error
    if not number.is_finite() or number < 0 or (positive and number == 0):
        message = "Enter a positive decimal" if positive else "Enter a non-negative decimal"
        raise ParameterValidationError(name, message)
    return number


def _period(value: object, field: str) -> int:
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 5:
        period = int(value)
        if 1 <= period <= MAX_AVERAGE_PERIOD:
            return period
    raise ParameterValidationError(field, f"Enter a whole number from 1 to {MAX_AVERAGE_PERIOD}")


def _threshold(payload: dict[str, object]) -> CloseThreshold:
    return CloseThreshold(decimal_parameter(payload["threshold"], "threshold", positive=True))


def _moving_average(payload: dict[str, object]) -> MovingAverage:
    fast = _period(payload["fast_period"], "fast_period")
    slow = _period(payload["slow_period"], "slow_period")
    if fast >= slow:
        raise ParameterValidationError("slow_period", "Slow period must exceed fast period")
    return MovingAverage(fast, slow)


def warmup_bars(model: StrategyModel) -> int:
    return model.slow_period - 1 if isinstance(model, MovingAverage) else 0


def start_strategy(model: StrategyModel) -> Strategy:
    return model.start() if isinstance(model, MovingAverage) else model


@dataclass(frozen=True)
class StrategyDefinition:
    identifier: StrategyId
    version: int
    name: str
    fields: tuple[FieldSpec, ...]
    parse: Callable[[dict[str, object]], StrategyModel]
    hourly: str
    equity_minute: str
    equity_daily: str
    paper_hourly: bool


THRESHOLD = StrategyDefinition(
    "close-threshold",
    CloseThreshold.version,
    "Close threshold",
    (("threshold", "Close threshold", "EUR", "100", True),),
    _threshold,
    "hourly-walk-forward-v1",
    "equity-minute-walk-forward-v1",
    "equity-daily-walk-forward-v2",
    paper_hourly=True,
)
MOVING = StrategyDefinition(
    "moving-average",
    MovingAverage.version,
    "Moving average crossover",
    (
        ("fast_period", "Fast period", "bars", "10", True),
        ("slow_period", "Slow period", "bars", "30", True),
    ),
    _moving_average,
    "hourly-moving-average-walk-forward-v1",
    "equity-minute-moving-average-walk-forward-v1",
    "equity-daily-moving-average-walk-forward-v2",
    paper_hourly=True,
)
STRATEGIES = {item.identifier: item for item in (THRESHOLD, MOVING)}


def definition(identifier: StrategyId) -> StrategyDefinition:
    if identifier not in STRATEGIES:
        raise ParameterValidationError("strategy", "Unknown strategy")
    return STRATEGIES[identifier]


def strategy_for_protocol(protocol: str | None) -> StrategyDefinition:
    for item in STRATEGIES.values():
        if protocol in (item.hourly, item.equity_minute, item.equity_daily):
            return item
    raise ValueError("Unsupported experiment protocol")


class ParameterField(TypedDict):
    path: str
    label: str
    unit: str
    default: str
    minimum: str
    exclusive_minimum: bool


def _fields(rows: tuple[FieldSpec, ...]) -> list[ParameterField]:
    return [
        {
            "path": path,
            "label": label,
            "unit": unit,
            "default": default,
            "minimum": "0",
            "exclusive_minimum": positive,
        }
        for path, label, unit, default, positive in rows
    ]


def strategy_catalog() -> list[dict[str, object]]:
    common = (
        ("initial_cash", "Starting cash", "EUR", "1000", True),
        ("order_quantity", "Order quantity", "base asset", "2", True),
        ("costs.commission_bps", "Commission", "bps", "50", False),
        ("costs.minimum_fee", "Minimum commission", "EUR", "1", False),
        ("costs.spread_bps", "Spread", "bps", "100", False),
        ("costs.slippage_bps", "Slippage", "bps per side", "50", False),
    )
    share_cost_fields = _fields(
        (
            ("costs.commission_per_share", "Commission per share", "USD", "0", False),
            ("costs.maximum_fee_bps", "Maximum commission", "bps", "100", False),
        )
    )
    assessment_cost_fields = _fields(
        (
            ("costs.sell_assessment_bps", "Sell assessment on notional", "bps", "0", False),
            ("costs.sell_assessment_per_share", "Sell assessment per share", "USD", "0", False),
            ("costs.maximum_sell_share_assessment", "Per-share assessment cap", "USD", "0", False),
        )
    )
    return [
        {
            "id": item.identifier,
            "version": item.version,
            "name": item.name,
            "fields": _fields((*item.fields, *common)),
            "share_cost_fields": share_cost_fields,
            "assessment_cost_fields": assessment_cost_fields,
            "protocols": {
                "hourly": item.hourly,
                "equity_minute": item.equity_minute,
                "equity_daily": item.equity_daily,
            },
            "paper_hourly": item.paper_hourly,
        }
        for item in STRATEGIES.values()
    ]
