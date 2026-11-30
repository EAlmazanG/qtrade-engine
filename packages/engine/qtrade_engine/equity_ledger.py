from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from decimal import Context, Decimal, localcontext

from qtrade_engine.backtest import Side


@dataclass(frozen=True)
class Split:
    new_shares: int
    old_shares: int

    def __post_init__(self) -> None:
        if self.new_shares <= 0 or self.old_shares <= 0:
            raise ValueError("A split requires a positive share ratio")


@dataclass(frozen=True)
class Dividend:
    event_id: str
    ex_date: date
    pay_date: date
    amount_per_share: Decimal

    def __post_init__(self) -> None:
        if (
            not self.event_id
            or self.pay_date < self.ex_date
            or not self.amount_per_share.is_finite()
            or self.amount_per_share <= 0
        ):
            raise ValueError("Invalid cash dividend")


@dataclass(frozen=True)
class Receivable:
    pay_date: date
    amount: Decimal

    def __post_init__(self) -> None:
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValueError("A dividend receivable requires a finite positive amount")


@dataclass(frozen=True)
class EquityLedger:
    cash: Decimal
    shares: Decimal = Decimal(0)
    receivables: tuple[Receivable, ...] = ()
    session: date | None = None

    def __post_init__(self) -> None:
        if not self.cash.is_finite() or self.cash < 0:
            raise ValueError("Cash must be finite and non-negative")
        if (
            not self.shares.is_finite()
            or self.shares < 0
            or self.shares != self.shares.to_integral_value()
        ):
            raise ValueError("The equity ledger requires whole non-negative shares")

    def open_session(
        self, day: date, *, split: Split | None = None, dividends: tuple[Dividend, ...] = ()
    ) -> EquityLedger:
        if self.session is not None and day <= self.session:
            raise ValueError("Equity sessions must advance in chronological order")
        if any(dividend.ex_date != day for dividend in dividends):
            raise ValueError("Apply dividends on their ex-date")
        if len({dividend.event_id for dividend in dividends}) != len(dividends):
            raise ValueError("Duplicate dividend event")

        with localcontext(Context(prec=34)):
            shares = self.shares
            if split is not None:
                shares, remainder = divmod(shares * split.new_shares, Decimal(split.old_shares))
                if remainder:
                    raise ValueError("Fractional split entitlements require cash-in-lieu data")
            due = self.receivables + tuple(
                Receivable(dividend.pay_date, shares * dividend.amount_per_share)
                for dividend in dividends
                if shares
            )
            return EquityLedger(
                self.cash + sum(item.amount for item in due if item.pay_date <= day),
                shares,
                tuple(item for item in due if item.pay_date > day),
                day,
            )

    def trade(
        self, side: Side, shares: Decimal, price: Decimal, commission: Decimal
    ) -> EquityLedger:
        if (
            self.session is None
            or side not in ("buy", "sell")
            or any(not value.is_finite() for value in (shares, price, commission))
            or shares <= 0
            or shares != shares.to_integral_value()
            or price <= 0
            or commission < 0
        ):
            raise ValueError("Invalid equity fill")
        with localcontext(Context(prec=34)):
            change = shares if side == "buy" else -shares
            return replace(
                self, cash=self.cash - change * price - commission, shares=self.shares + change
            )

    def market_value(self, price: Decimal) -> Decimal:
        if not price.is_finite() or price <= 0:
            raise ValueError("Mark-to-market price must be finite and positive")
        with localcontext(Context(prec=34)):
            return self.cash + self.shares * price + sum(item.amount for item in self.receivables)
