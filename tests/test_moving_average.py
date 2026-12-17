from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import BacktestResult, Candle, ExecutionCosts, run_backtest
from qtrade_engine.equity_ledger import Split
from qtrade_engine.equity_replay import EquitySession, replay_equity
from qtrade_engine.indicators import RollingMean
from qtrade_engine.moving_average import MovingAverage

COSTS = ExecutionCosts(*map(Decimal, (0, 0, 0, 0)))
START = datetime(2026, 1, 5, 14, 30, tzinfo=UTC)


def bar(stamp: datetime, opening: int, closing: int) -> Candle:
    return Candle(
        stamp,
        stamp + timedelta(minutes=1),
        Decimal(opening),
        Decimal(max(opening, closing)),
        Decimal(min(opening, closing)),
        Decimal(closing),
        Decimal(1),
    )


class MovingAverageTest(TestCase):
    def test_rolls_over_a_complete_window(self) -> None:
        mean = RollingMean(2)
        self.assertEqual([mean.update(Decimal(i)) for i in (2, 4, 8)], [None, 3, 6])

    def test_close_only_decision_fills_at_following_open_and_replays_identically(self) -> None:
        first = bar(START, 9, 10)
        second = bar(START + timedelta(minutes=1), 10, 12)
        third = bar(START + timedelta(minutes=2), 13, 14)
        changed = bar(third.opened_at, 13, 8)
        strategy = MovingAverage(1, 2)

        def replay(final: Candle) -> BacktestResult:
            return run_backtest(
                (first, second, final),
                strategy.start(),
                COSTS,
                initial_cash=Decimal(100),
                order_quantity=Decimal(1),
            )

        result = replay(third)
        self.assertEqual(result, replay(third))
        self.assertEqual(result.signals[0].available_at, second.closed_at)
        self.assertEqual(result.fills[0].filled_at, third.opened_at)
        self.assertEqual(result.fills[0].price, 13)
        self.assertEqual(result.fills, replay(changed).fills)
        self.assertIsNotNone(replay(changed).pending_signal)

    def test_split_rebases_the_indicator_before_the_first_post_split_signal(self) -> None:
        tomorrow = START + timedelta(days=1)
        sessions = (
            EquitySession(
                START.date(),
                (bar(START, 100, 100), bar(START + timedelta(minutes=1), 100, 104)),
            ),
            EquitySession(tomorrow.date(), (bar(tomorrow, 52, 53),), split=Split(2, 1)),
        )
        result = replay_equity(
            sessions,
            MovingAverage(1, 2).start(),
            COSTS,
            initial_cash=Decimal(1000),
            order_quantity=Decimal(1),
        )
        self.assertEqual(len(result.signals), 1)
        self.assertEqual(result.fills[0].price, 52)
