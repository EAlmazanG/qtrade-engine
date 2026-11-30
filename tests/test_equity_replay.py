from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import Candle, CloseThreshold, ExecutionCosts
from qtrade_engine.equity_ledger import Dividend, Split
from qtrade_engine.equity_replay import EquitySession, replay_equity


def bar(day: date, minute: int, opening: int, closing: int) -> Candle:
    opened = datetime(day.year, day.month, day.day, 14, minute, tzinfo=UTC)
    return Candle(
        opened,
        opened + timedelta(minutes=1),
        Decimal(opening),
        Decimal(max(opening, closing)),
        Decimal(min(opening, closing)),
        Decimal(closing),
        Decimal(1),
    )


class EquityReplayTest(TestCase):
    def test_accounts_for_split_and_dividend_before_filling_pending_sale(self) -> None:
        first, second = date(2026, 1, 5), date(2026, 1, 6)
        sessions = (
            EquitySession(first, (bar(first, 30, 101, 105), bar(first, 31, 110, 90))),
            EquitySession(
                second,
                (bar(second, 30, 50, 50),),
                split=Split(2, 1),
                dividends=(Dividend("fixture", second, second + timedelta(days=1), Decimal(1)),),
            ),
        )
        result = replay_equity(
            sessions,
            CloseThreshold(Decimal(100)),
            ExecutionCosts(*map(Decimal, (0, 1, 0, 0))),
            initial_cash=Decimal(1000),
            order_quantity=Decimal(2),
        )
        buy, sale = result.fills
        self.assertEqual((buy.quantity, buy.cash_after), (2, 779))
        self.assertEqual((sale.quantity, sale.cash_after), (4, 978))
        self.assertEqual(sale.filled_at, sessions[1].candles[0].opened_at)
        self.assertEqual((result.net_pnl, result.gross_pnl, result.total_cost), (-18, -16, 2))

    def test_rejects_fractional_orders_and_missing_intraday_minutes(self) -> None:
        day = date(2026, 1, 5)
        sessions = (EquitySession(day, (bar(day, 30, 100, 100), bar(day, 32, 110, 90))),)
        costs = ExecutionCosts(*map(Decimal, (0, 1, 0, 0)))
        with self.assertRaisesRegex(ValueError, "whole-share"):
            replay_equity(
                sessions,
                CloseThreshold(Decimal(100)),
                costs,
                initial_cash=Decimal(1000),
                order_quantity=Decimal("1.5"),
            )
        with self.assertRaisesRegex(ValueError, "contiguous"):
            replay_equity(
                sessions,
                CloseThreshold(Decimal(100)),
                costs,
                initial_cash=Decimal(1000),
                order_quantity=Decimal(2),
            )
