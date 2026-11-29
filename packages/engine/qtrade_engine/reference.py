"""A synthetic, next-bar execution oracle used to test time and ledger semantics."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

Side = Literal["buy", "sell"]


@dataclass(frozen=True)
class Bar:
    opened_at: datetime
    closed_at: datetime
    opening: Decimal
    closing: Decimal

    def __post_init__(self) -> None:
        if self.opened_at.utcoffset() is None or self.closed_at.utcoffset() is None:
            raise ValueError("Bar timestamps must include a timezone")
        if self.opened_at >= self.closed_at:
            raise ValueError("Bar open must precede its close")
        if any(not price.is_finite() or price <= 0 for price in (self.opening, self.closing)):
            raise ValueError("Bar prices must be finite and positive")


@dataclass(frozen=True)
class Fill:
    side: Side
    signal_at: datetime
    filled_at: datetime
    price: Decimal
    fee: Decimal
    cash_after: Decimal
    units_after: int


@dataclass(frozen=True)
class ReplayResult:
    fills: tuple[Fill, ...]
    cash: Decimal
    units: int
    equity: Decimal


def replay(
    bars: Sequence[Bar], *, initial_cash: Decimal, threshold: Decimal, fee: Decimal
) -> ReplayResult:
    """Validate one-unit cash accounting against a synthetic threshold signal."""
    for value in (initial_cash, threshold, fee):
        if not value.is_finite() or value < 0:
            raise ValueError("Cash, threshold and fee must be finite and non-negative")

    cash, units = initial_cash, 0
    pending: tuple[Side, datetime] | None = None
    last_bar: Bar | None = None
    fills: list[Fill] = []

    for bar in bars:
        if last_bar is not None and bar.opened_at < last_bar.closed_at:
            raise ValueError("Bars must be ordered and must not overlap")

        if pending is not None:
            side, signal_at = pending
            if side == "buy" and cash >= bar.opening + fee:
                cash -= bar.opening + fee
                units = 1
                fills.append(Fill(side, signal_at, bar.opened_at, bar.opening, fee, cash, units))
            elif side == "sell":
                cash += bar.opening - fee
                units = 0
                fills.append(Fill(side, signal_at, bar.opened_at, bar.opening, fee, cash, units))

        pending = None
        if units == 0 and bar.closing >= threshold:
            pending = ("buy", bar.closed_at)
        elif units == 1 and bar.closing < threshold:
            pending = ("sell", bar.closed_at)
        last_bar = bar

    equity = cash if last_bar is None else cash + units * last_bar.closing
    return ReplayResult(tuple(fills), cash, units, equity)
