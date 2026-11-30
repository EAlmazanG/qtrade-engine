from typing import TypedDict

from qtrade_engine.backtest import CloseThreshold


class ParameterField(TypedDict):
    path: str
    label: str
    unit: str
    default: str
    minimum: str
    exclusive_minimum: bool


def parameter_fields() -> list[ParameterField]:
    return [
        {
            "path": path,
            "label": label,
            "unit": unit,
            "default": default,
            "minimum": "0",
            "exclusive_minimum": positive,
        }
        for path, label, unit, default, positive in (
            ("threshold", "Close threshold", "EUR", "100", True),
            ("initial_cash", "Starting cash", "EUR", "1000", True),
            ("order_quantity", "Order quantity", "base asset", "2", True),
            ("costs.commission_bps", "Commission", "bps", "50", False),
            ("costs.minimum_fee", "Minimum commission", "EUR", "1", False),
            ("costs.spread_bps", "Spread", "bps", "100", False),
            ("costs.slippage_bps", "Slippage", "bps per side", "50", False),
        )
    ]


STRATEGY_ID = CloseThreshold.identifier
STRATEGY_VERSION = CloseThreshold.version
