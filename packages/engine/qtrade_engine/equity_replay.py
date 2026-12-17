from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, localcontext
from typing import Protocol, runtime_checkable

from qtrade_engine.backtest import (
    AssessedShareCosts,
    BacktestResult,
    Candle,
    EquityPoint,
    ExecutionCosts,
    Fill,
    Rejection,
    Signal,
    Strategy,
)
from qtrade_engine.equity_ledger import Dividend, EquityLedger, Split


@dataclass(frozen=True)
class EquitySession:
    day: date
    candles: tuple[Candle, ...]
    split: Split | None = None
    dividends: tuple[Dividend, ...] = ()


@dataclass(frozen=True)
class AssessedEquityFill(Fill):
    sell_assessments: Decimal


@runtime_checkable
class SplitAwareStrategy(Protocol):
    def on_split(self, new_shares: int, old_shares: int) -> None: ...


def replay_equity(
    sessions: Sequence[EquitySession],
    strategy: Strategy,
    costs: ExecutionCosts,
    *,
    initial_cash: Decimal,
    order_quantity: Decimal,
    warmup: Sequence[EquitySession] = (),
) -> BacktestResult:
    if (
        not initial_cash.is_finite()
        or initial_cash <= 0
        or not order_quantity.is_finite()
        or order_quantity <= 0
        or order_quantity != order_quantity.to_integral_value()
    ):
        raise ValueError("Equity replay requires positive cash and a positive whole-share quantity")
    if not sessions:
        raise ValueError("At least one equity session is required")

    with localcontext(Context(prec=34)):
        previous_day = None
        previous_close = None
        boundary = sessions[0].candles[0].opened_at if sessions[0].candles else None
        for session in warmup:
            if (
                not session.candles
                or boundary is None
                or session.day > sessions[0].day
                or (previous_day is not None and session.day <= previous_day)
            ):
                raise ValueError("Invalid equity warm-up session")
            previous_day = session.day
            _apply_split(strategy, session)
            for candle in session.candles:
                if candle.closed_at > boundary or (
                    previous_close is not None and candle.opened_at < previous_close
                ):
                    raise ValueError("Warm-up must precede the scored window without overlaps")
                strategy.target_position(candle)
                previous_close = candle.closed_at
        return _replay(sessions, strategy, costs, initial_cash, order_quantity)


def _apply_split(strategy: Strategy, session: EquitySession) -> None:
    if session.split is not None and isinstance(strategy, SplitAwareStrategy):
        strategy.on_split(session.split.new_shares, session.split.old_shares)


def _replay(
    sessions: Sequence[EquitySession],
    strategy: Strategy,
    costs: ExecutionCosts,
    initial_cash: Decimal,
    order_quantity: Decimal,
) -> BacktestResult:
    net = gross = EquityLedger(initial_cash)
    peak = initial_cash
    drawdown = Decimal(0)
    pending = None
    previous_close = None
    signals: list[Signal] = []
    fills: list[Fill] = []
    rejections: list[Rejection] = []
    curve: list[EquityPoint] = []
    assessed_costs = costs if isinstance(costs, AssessedShareCosts) else None

    for session in sessions:
        if not session.candles:
            raise ValueError("An equity session requires candles")
        net = net.open_session(session.day, split=session.split, dividends=session.dividends)
        gross = gross.open_session(session.day, split=session.split, dividends=session.dividends)
        _apply_split(strategy, session)

        for index, candle in enumerate(session.candles):
            if previous_close is not None and (
                candle.opened_at < previous_close or (index and candle.opened_at != previous_close)
            ):
                raise ValueError(
                    "Equity candles must be ordered and contiguous within each session"
                )
            previous_close = candle.closed_at

            if pending is not None:
                shares = order_quantity if pending.side == "buy" else net.shares
                price = costs.execution_price(candle.opening, pending.side)
                notional = shares * price
                commission = costs.commission(notional, quantity=shares)
                assessments = (
                    assessed_costs.assess_sale(price, shares)
                    if assessed_costs is not None and pending.side == "sell"
                    else Decimal(0)
                )
                fees = commission + assessments
                debit = notional if pending.side == "buy" else -notional
                if net.cash - debit < fees:
                    rejections.append(Rejection(pending, candle.opened_at))
                else:
                    net = net.trade(pending.side, shares, price, fees)
                    gross = gross.trade(pending.side, shares, candle.opening, Decimal(0))
                    fill = Fill(
                        pending,
                        candle.opened_at,
                        shares,
                        candle.opening,
                        price,
                        commission,
                        net.cash,
                        net.shares,
                    )
                    fills.append(
                        AssessedEquityFill(**vars(fill), sell_assessments=assessments)
                        if assessed_costs is not None
                        else fill
                    )
                pending = None

            target = strategy.target_position(candle)
            if target != bool(net.shares):
                pending = Signal("buy" if target else "sell", candle.closed_at)
                signals.append(pending)

            equity = net.market_value(candle.closing)
            curve.append(EquityPoint(candle.closed_at, equity))
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)

    final_price = sessions[-1].candles[-1].closing
    net_pnl = curve[-1].net_equity - initial_cash
    gross_pnl = gross.market_value(final_price) - initial_cash
    return BacktestResult(
        tuple(signals),
        tuple(fills),
        tuple(rejections),
        pending,
        tuple(curve),
        net.cash,
        net.shares,
        gross_pnl,
        net_pnl,
        gross_pnl - net_pnl,
        net_pnl / initial_cash,
        drawdown,
    )
