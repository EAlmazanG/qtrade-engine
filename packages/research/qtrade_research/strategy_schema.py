from typing import TypedDict

from qtrade_engine.backtest import CloseThreshold
from qtrade_engine.moving_average import MovingAverage


class ParameterField(TypedDict):
    path: str
    label: str
    unit: str
    default: str
    minimum: str
    exclusive_minimum: bool


def _fields(rows: tuple[tuple[str, str, str, str, bool], ...]) -> list[ParameterField]:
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
            "id": CloseThreshold.identifier,
            "version": CloseThreshold.version,
            "name": "Close threshold",
            "fields": _fields((("threshold", "Close threshold", "EUR", "100", True), *common)),
            "share_cost_fields": share_cost_fields,
            "assessment_cost_fields": assessment_cost_fields,
        },
        {
            "id": MovingAverage.identifier,
            "version": MovingAverage.version,
            "name": "Moving average crossover",
            "fields": _fields(
                (
                    ("fast_period", "Fast period", "bars", "10", True),
                    ("slow_period", "Slow period", "bars", "30", True),
                    *common,
                )
            ),
            "share_cost_fields": share_cost_fields,
            "assessment_cost_fields": assessment_cost_fields,
        },
    ]
