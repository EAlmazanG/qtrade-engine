from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import (
    AssessedShareCosts,
    Candle,
    CloseThreshold,
    ExecutionCosts,
    ShareExecutionCosts,
)
from qtrade_engine.equity_ledger import Dividend, Split
from qtrade_engine.equity_replay import AssessedEquityFill, EquitySession, replay_equity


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
    def test_sell_assessments_use_post_split_shares_and_separate_broker_commission(self) -> None:
        costs = AssessedShareCosts(
            *map(Decimal, ("0", "0.35", "0", "0", "0.0035", "100", "0.206", "0.000195", "0.0005"))
        )
        first, second = date(2026, 1, 5), date(2026, 1, 6)
        history = (
            EquitySession(first, (bar(first, 30, 101, 105), bar(first, 31, 110, 90))),
            EquitySession(second, (bar(second, 30, 50, 50),), split=Split(2, 1)),
        )
        report = replay_equity(
            history,
            CloseThreshold(Decimal(100)),
            costs,
            initial_cash=Decimal(1000),
            order_quantity=Decimal(2),
        )
        buy, sale = report.fills
        assert isinstance(buy, AssessedEquityFill) and isinstance(sale, AssessedEquityFill)
        self.assertEqual((buy.sell_assessments, sale.sell_assessments), (0, Decimal("0.00462")))
        self.assertEqual((buy.commission, sale.commission), (Decimal("0.35"), Decimal("0.35")))
        self.assertEqual(report.total_cost, Decimal("0.70462"))

    def test_share_commission_respects_the_floor_cap_and_split_quantity(self) -> None:
        costs = ShareExecutionCosts(*map(Decimal, ("0", "0.35", "0", "0", "0.2", "100")))
        self.assertEqual(costs.commission(Decimal(20), quantity=Decimal(1)), Decimal("0.20"))
        self.assertEqual(costs.commission(Decimal(100), quantity=Decimal(1)), Decimal("0.35"))
        first, second = date(2026, 1, 5), date(2026, 1, 6)
        history = (
            EquitySession(first, (bar(first, 30, 101, 105), bar(first, 31, 110, 90))),
            EquitySession(second, (bar(second, 30, 50, 50),), split=Split(2, 1)),
        )
        result = replay_equity(
            history,
            CloseThreshold(Decimal(100)),
            costs,
            initial_cash=Decimal(1000),
            order_quantity=Decimal(2),
        )
        self.assertEqual([fill.quantity for fill in result.fills], [2, 4])
        self.assertEqual(
            [fill.commission for fill in result.fills], list(map(Decimal, ("0.4", "0.8")))
        )
        self.assertEqual(result.total_cost, Decimal("1.2"))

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


class EquityExperimentWindowTest(TestCase):
    def test_trial_identity_includes_equity_cadence(self) -> None:
        from qtrade_research.backtest import Parameters
        from qtrade_research.experiment import Window, equity_window, score
        from qtrade_research.experiment_spec import CostScenario

        day = date(2026, 1, 5)
        sessions = (EquitySession(day, (bar(day, 30, 101, 105), bar(day, 31, 110, 90))),)
        parameters = Parameters(
            CloseThreshold(Decimal(100)),
            ExecutionCosts(*map(Decimal, (0, 0, 0, 0))),
            Decimal(1000),
            Decimal(1),
        )
        scenario = CostScenario("base", Decimal(1))

        def trial(daily: bool) -> str:
            window = equity_window(sessions, Window(0, 2, 0), daily=daily)
            return score(window, parameters, Decimal(100), scenario).id

        self.assertNotEqual(trial(True), trial(False))
        self.assertEqual(trial(True), trial(True))

    def test_daily_window_keeps_exact_bounds_and_actions(self) -> None:
        from qtrade_research.experiment import Window, equity_window

        days = [date(2026, 1, i) for i in range(5, 10)]
        sessions = tuple(
            EquitySession(day, (bar(day, 30, 101, 105),), split=Split(2, 1) if i == 3 else None)
            for i, day in enumerate(days)
        )
        interval = Window(3, 5, 2)
        daily = equity_window(sessions, interval, daily=True)
        reference = equity_window(sessions, interval)
        self.assertEqual(daily.fingerprint, reference.fingerprint)
        self.assertEqual(daily.warmup_sessions, sessions[2:3])
        self.assertEqual(daily.scored_sessions, sessions[3:])

    def test_sliced_windows_apply_actions_once_and_ignore_future_actions(self) -> None:
        from qtrade_research.experiment import Window, equity_window

        first, second = date(2026, 1, 5), date(2026, 1, 6)
        start = EquitySession(first, (bar(first, 30, 101, 105), bar(first, 31, 110, 90)))
        affected = EquitySession(
            second,
            (bar(second, 30, 50, 50), bar(second, 31, 51, 52)),
            split=Split(2, 1),
            dividends=(Dividend("fixture", second, second + timedelta(days=1), Decimal(1)),),
        )
        history = start, affected
        training = equity_window(history, Window(0, 2, 0))
        without_actions = equity_window(
            (start, EquitySession(second, affected.candles)), Window(0, 2, 0)
        )
        self.assertEqual(training.fingerprint, without_actions.fingerprint)
        scored = equity_window(history, Window(3, 4, 0))
        self.assertEqual(scored.warmup_sessions[-1].split, Split(2, 1))
        self.assertIsNone(scored.scored_sessions[0].split)
        self.assertEqual(scored.scored_sessions[0].dividends, ())
        result = replay_equity(
            scored.scored_sessions,
            CloseThreshold(Decimal(100)),
            ExecutionCosts(*map(Decimal, (0, 0, 0, 0))),
            initial_cash=Decimal(1000),
            order_quantity=Decimal(2),
            warmup=scored.warmup_sessions,
        )
        self.assertEqual(result.cash, 1000)
        self.assertEqual(result.fills, ())
