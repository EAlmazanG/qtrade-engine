from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, localcontext
from typing import ClassVar, Literal, Protocol

Position = Literal[0, 1]
Side = Literal["buy", "sell"]
BASIS_POINTS = Decimal(10_000)


@dataclass(frozen=True, slots=True)
class Candle:
    opened_at: datetime
    closed_at: datetime
    opening: Decimal
    high: Decimal
    low: Decimal
    closing: Decimal
    volume: Decimal

    def __post_init__(self) -> None:
        if self.opened_at.utcoffset() is None or self.closed_at.utcoffset() is None:
            raise ValueError("Candle timestamps must include an offset")
        if self.opened_at >= self.closed_at:
            raise ValueError("Candle open must precede its close")
        prices = (self.opening, self.high, self.low, self.closing)
        if any(not price.is_finite() or price <= 0 for price in prices):
            raise ValueError("Candle prices must be finite and positive")
        if (
            not self.low
            <= min(self.opening, self.closing)
            <= max(self.opening, self.closing)
            <= self.high
        ):
            raise ValueError("Candle prices must lie between the low and high")
        if not self.volume.is_finite() or self.volume < 0:
            raise ValueError("Candle volume must be finite and non-negative")


class Strategy(Protocol):
    identifier: ClassVar[str]
    version: ClassVar[int]

    def target_position(self, candle: Candle) -> Position: ...


@dataclass(frozen=True)
class CloseThreshold:
    identifier: ClassVar[str] = "close-threshold"
    version: ClassVar[int] = 1
    threshold: Decimal

    def __post_init__(self) -> None:
        if not self.threshold.is_finite() or self.threshold <= 0:
            raise ValueError("Close threshold must be finite and positive")

    def target_position(self, candle: Candle) -> Position:
        return 1 if candle.closing >= self.threshold else 0


@dataclass(frozen=True)
class ExecutionCosts:
    version: ClassVar[int] = 1
    commission_bps: Decimal
    minimum_fee: Decimal
    spread_bps: Decimal
    slippage_bps: Decimal

    def __post_init__(self) -> None:
        values = (self.commission_bps, self.minimum_fee, self.spread_bps, self.slippage_bps)
        if any(not value.is_finite() or value < 0 for value in values):
            raise ValueError("Execution costs must be finite and non-negative")
        if self.spread_bps / 2 + self.slippage_bps >= BASIS_POINTS:
            raise ValueError("Half-spread plus slippage must be below 10,000 basis points")

    def execution_price(self, reference_price: Decimal, side: Side) -> Decimal:
        adjustment = (self.spread_bps / 2 + self.slippage_bps) / BASIS_POINTS
        direction = 1 if side == "buy" else -1
        return reference_price * (1 + direction * adjustment)

    def commission(self, notional: Decimal, *, quantity: Decimal | None = None) -> Decimal:
        return max(self.minimum_fee, notional * self.commission_bps / BASIS_POINTS)


@dataclass(frozen=True)
class ShareExecutionCosts(ExecutionCosts):
    version: ClassVar[int] = 2
    commission_per_share: Decimal
    maximum_fee_bps: Decimal

    def __post_init__(self) -> None:
        super().__post_init__()
        fees = (self.commission_per_share, self.maximum_fee_bps)
        if self.commission_bps or any(not fee.is_finite() or fee < 0 for fee in fees):
            raise ValueError(
                "Share commissions require non-negative amounts and zero commission bps"
            )

    def commission(self, notional: Decimal, *, quantity: Decimal | None = None) -> Decimal:
        if quantity is None:
            raise ValueError("A per-share commission requires the executed share quantity")
        commission = max(self.minimum_fee, quantity * self.commission_per_share)
        return min(commission, notional * self.maximum_fee_bps / BASIS_POINTS)


@dataclass(frozen=True)
class AssessedShareCosts(ShareExecutionCosts):
    version: ClassVar[int] = 3
    sell_assessment_bps: Decimal
    sell_assessment_per_share: Decimal
    maximum_sell_share_assessment: Decimal

    def __post_init__(self) -> None:
        super().__post_init__()
        fees = (
            self.sell_assessment_bps,
            self.sell_assessment_per_share,
            self.maximum_sell_share_assessment,
        )
        if any(not fee.is_finite() or fee < 0 for fee in fees):
            raise ValueError("Sell assessment amounts must be finite and non-negative")

    def assess_sale(self, price: Decimal, shares: Decimal) -> Decimal:
        fee = price * shares * self.sell_assessment_bps / BASIS_POINTS
        if price >= self.sell_assessment_per_share:
            fee += min(shares * self.sell_assessment_per_share, self.maximum_sell_share_assessment)
        return fee


@dataclass(frozen=True, slots=True)
class Signal:
    side: Side
    available_at: datetime


@dataclass(frozen=True)
class Fill:
    signal: Signal
    filled_at: datetime
    quantity: Decimal
    reference_price: Decimal
    price: Decimal
    commission: Decimal
    cash_after: Decimal
    quantity_after: Decimal


@dataclass(frozen=True, slots=True)
class Rejection:
    signal: Signal
    rejected_at: datetime
    reason: Literal["insufficient_cash"] = "insufficient_cash"


@dataclass(frozen=True, slots=True)
class EquityPoint:
    closed_at: datetime
    net_equity: Decimal


@dataclass(frozen=True)
class BacktestResult:
    signals: tuple[Signal, ...]
    fills: tuple[Fill, ...]
    rejections: tuple[Rejection, ...]
    pending_signal: Signal | None
    equity_curve: tuple[EquityPoint, ...]
    cash: Decimal
    quantity: Decimal
    gross_pnl: Decimal
    net_pnl: Decimal
    total_cost: Decimal
    net_return: Decimal
    max_drawdown: Decimal


class DrawdownTracker:
    def __init__(self, initial: Decimal) -> None:
        self.peak = self.trough = initial
        self.maximum = Decimal(0)

    def observe(self, equity: Decimal) -> None:
        if equity > self.peak:
            self.peak = self.trough = equity
        elif equity < self.trough:
            self.trough = equity
            self.maximum = max(self.maximum, (self.peak - equity) / self.peak)


def run_backtest(
    candles: Sequence[Candle],
    strategy: Strategy,
    costs: ExecutionCosts,
    *,
    initial_cash: Decimal,
    order_quantity: Decimal,
    warmup: Sequence[Candle] = (),
) -> BacktestResult:
    values = (initial_cash, order_quantity)
    if any(not value.is_finite() or value <= 0 for value in values):
        raise ValueError("Initial cash and order quantity must be finite and positive")
    if not candles:
        raise ValueError("At least one candle is required")

    with localcontext(Context(prec=34)):
        previous_close = None
        for candle in warmup:
            if previous_close is not None and candle.opened_at < previous_close:
                raise ValueError("Warm-up candles must be ordered and must not overlap")
            if candle.closed_at > candles[0].opened_at:
                raise ValueError("Warm-up candles must precede the scored window")
            strategy.target_position(candle)
            previous_close = candle.closed_at
        return _replay(candles, strategy, costs, initial_cash, order_quantity)


def _replay(
    candles: Sequence[Candle],
    strategy: Strategy,
    costs: ExecutionCosts,
    initial_cash: Decimal,
    order_quantity: Decimal,
) -> BacktestResult:
    cash = initial_cash
    gross_cash = initial_cash
    quantity = Decimal(0)
    drawdown = DrawdownTracker(initial_cash)
    pending = None
    previous_close = None
    signals: list[Signal] = []
    fills: list[Fill] = []
    rejections: list[Rejection] = []
    equity_curve: list[EquityPoint] = []

    for candle in candles:
        if previous_close is not None and candle.opened_at < previous_close:
            raise ValueError("Candles must be ordered and must not overlap")
        previous_close = candle.closed_at

        if pending is not None:
            price = costs.execution_price(candle.opening, pending.side)
            notional = order_quantity * price
            fee = costs.commission(notional)
            direction = 1 if pending.side == "buy" else -1
            cash_after = cash - direction * notional - fee
            if cash_after < 0:
                rejections.append(Rejection(pending, candle.opened_at))
            else:
                cash = cash_after
                quantity += direction * order_quantity
                gross_cash -= direction * order_quantity * candle.opening
                fills.append(
                    Fill(
                        pending,
                        candle.opened_at,
                        order_quantity,
                        candle.opening,
                        price,
                        fee,
                        cash,
                        quantity,
                    )
                )
            pending = None

        position = 1 if quantity else 0
        target = strategy.target_position(candle)
        if target != position:
            pending = Signal("buy" if target else "sell", candle.closed_at)
            signals.append(pending)

        equity = cash + quantity * candle.closing
        equity_curve.append(EquityPoint(candle.closed_at, equity))
        drawdown.observe(equity)

    net_pnl = equity_curve[-1].net_equity - initial_cash
    gross_pnl = gross_cash + quantity * candles[-1].closing - initial_cash
    return BacktestResult(
        tuple(signals),
        tuple(fills),
        tuple(rejections),
        pending,
        tuple(equity_curve),
        cash,
        quantity,
        gross_pnl,
        net_pnl,
        gross_pnl - net_pnl,
        net_pnl / initial_cash,
        drawdown.maximum,
    )
