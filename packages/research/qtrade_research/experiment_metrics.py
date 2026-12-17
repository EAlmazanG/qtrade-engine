from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from qtrade_engine.backtest import BacktestResult, Candle, Position


class BuyAndHold:
    identifier: ClassVar[str] = "buy-and-hold"
    version: ClassVar[int] = 1

    def target_position(self, candle: Candle) -> Position:
        return 1


@dataclass(frozen=True)
class Metrics:
    net_return: Decimal
    max_drawdown: Decimal
    drawdown_duration_bars: int
    volatility_hourly: Decimal | None
    sharpe_hourly: Decimal | None
    exposure: Decimal
    turnover: Decimal
    total_cost: Decimal
    fills: int
    rejected_orders: int


def summarize(
    result: BacktestResult, candles: Sequence[Candle], cash: Decimal, *, hourly: bool = True
) -> Metrics:
    previous = peak = cash
    duration = max_duration = exposed = 0
    position = Decimal(0)
    returns: list[Decimal] = []
    fills_at_open = {fill.filled_at: fill for fill in result.fills}

    for candle, point in zip(candles, result.equity_curve, strict=True):
        fill = fills_at_open.get(candle.opened_at)
        if fill is not None:
            position = fill.quantity_after
        exposed += int(position > 0)
        equity = point.net_equity
        if hourly and previous > 0:
            returns.append(equity / previous - 1)
        previous = equity
        peak = max(peak, equity)
        duration = duration + 1 if equity < peak else 0
        max_duration = max(max_duration, duration)

    volatility = sharpe = None
    if len(returns) == len(candles) and len(returns) >= 2:
        mean = sum(returns, Decimal(0)) / len(returns)
        variance = sum(((value - mean) ** 2 for value in returns), Decimal(0)) / (len(returns) - 1)
        volatility = variance.sqrt()
        sharpe = mean / volatility if volatility else None

    return Metrics(
        result.net_return,
        result.max_drawdown,
        max_duration,
        volatility,
        sharpe,
        Decimal(exposed) / len(candles),
        sum((fill.quantity * fill.price for fill in result.fills), Decimal(0)) / cash,
        result.total_cost,
        len(result.fills),
        len(result.rejections),
    )
