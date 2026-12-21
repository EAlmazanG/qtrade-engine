from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import Candle
from qtrade_engine.pattern_context import ContextScanner, validate_conditions
from qtrade_engine.scanner import PatternScanner
from qtrade_research.pattern_lab import Sample, detect, study

START = datetime(2026, 1, 1, tzinfo=UTC)
SOURCE = "kraken-ohlcvt"


def bar(i: int, close: int = 100, *, duration: int = 60) -> Candle:
    stamp = START + timedelta(minutes=i * duration)
    return Candle(
        stamp,
        stamp + timedelta(minutes=duration),
        *map(Decimal, (100, max(101, close), min(99, close), close, 1)),
    )


def hours(count: int) -> list[Sample]:
    return [Sample(bar(i), i % 24) for i in range(count)]


class ContextTests(TestCase):
    def test_same_event_on_two_clocks_uses_only_completed_bars(self) -> None:
        names = ("doji", "doji@4h:1:0")

        def replay(price: int):
            data = hours(88)
            data[-1] = Sample(bar(87, price), 15)
            return detect(data, False, context=ContextScanner(SOURCE, names))

        initial = replay(100)
        changed = replay(120)
        self.assertEqual(initial[:-1], changed[:-1])
        self.assertFalse(initial[82].names)
        self.assertEqual(initial[83].names, set(names))
        self.assertEqual(dict(initial[86].evidence)[names[1]], bar(83).closed_at)
        self.assertNotIn(names[1], changed[87].names)
        self.assertIn(names[1], initial[87].names)

    def test_lag_and_trailing_window_expire(self) -> None:
        names = ("doji", "bullish_marubozu@base:3:1")
        data = hours(40)
        data[30] = Sample(bar(30, 120), 6)
        result = detect(data, False, context=ContextScanner(SOURCE, names))
        self.assertEqual([i for i, x in enumerate(result) if names[1] in x.names], [31, 32, 33])
        self.assertEqual(dict(result[33].evidence)[names[1]], bar(30).closed_at)
        data[32] = Sample(bar(32), 8, reset=True)
        self.assertFalse(detect(data, False, context=ContextScanner(SOURCE, names))[33].names)

    def test_five_minute_trigger_and_fifteen_minute_context(self) -> None:
        names = ("doji@5m:1:0", "doji@15m:2:0")
        scanner = ContextScanner("us-equity-session", names)
        data = [Sample(bar(i, duration=1), i) for i in range(340)]
        result = detect(data, True, context=scanner)
        self.assertEqual(
            [i for i, x in enumerate(result) if x.names == set(names)], [329, 334, 339]
        )
        self.assertEqual(dict(result[339].evidence)[names[1]], data[329].bar.closed_at)

    def test_trend_is_a_persistent_state(self) -> None:
        rules = ("doji", "trend_up@4h:1:0", "ema_bull@4h:1:0", "rsi_above_50@4h:1:0")
        scanner = ContextScanner(SOURCE, rules)
        data = [Sample(bar(i, 100 + i), i % 24) for i in range(210)]
        result = detect(data, False, context=scanner)
        self.assertFalse(result[202].names)
        self.assertEqual(result[203].names, set(rules[1:]))
        self.assertEqual(result[204].names, result[203].names)

    def test_early_close_and_new_session_discard_partial_hour(self) -> None:
        context = ContextScanner("us-equity-series", ("doji", "doji@1h:1:0", "doji@1d:1:0"))
        tools = PatternScanner()
        for i in range(210):
            context.update(tools.update(bar(i, duration=1)), i, i == 209)
        self.assertEqual(context.higher["1d"].history[-1].reading.candle.volume, 210)
        self.assertEqual(context.higher["1h"].count, 3)
        for i in range(60):
            context.update(tools.update(bar(1440 + i, duration=1)), i)
        self.assertEqual(context.higher["1h"].count, 4)
        self.assertEqual(context.higher["1h"].history[-1].reading.candle.volume, 60)

    def test_week_waits_until_calendar_rollover(self) -> None:
        context = ContextScanner("us-equity-daily", ("doji", "doji@1w:1:0"))
        tools = PatternScanner()
        for i in (0, 1, 4, 5, 6, 7, 8):
            context.update(tools.update(bar(i, duration=1440)))
        self.assertEqual(context.higher["1w"].count, 0)
        context.update(tools.update(bar(11, duration=1440)))
        self.assertEqual(context.higher["1w"].history[-1].reading.candle.volume, 5)

    def test_invalid_queries(self) -> None:
        for rules in [
            ("doji", "doji@base:3:0"),
            ("doji", "rsi_above_50@base:2:0"),
            ("doji", "hammer_shape@15m:1:0"),
            ("doji", "vwap_up@1d:2:0"),
            ("doji@4h:2:0", "trend_up@1d:1:0"),
            ("doji", "doji@4h:0:1"),
        ]:
            with self.assertRaises(ValueError):
                validate_conditions(rules, SOURCE)

    def test_study_identity_and_embargo(self) -> None:
        def run(key: str):
            return study(
                hours(90), "TEST", SOURCE, "fixture", cost_bps=Decimal(0), combination=("doji", key)
            )

        first = run("doji@4h:1:0")
        self.assertNotEqual(first["id"], run("doji@4h:2:0")["id"])
        self.assertGreaterEqual(first["config"]["embargo_bars"], 140 * 4)

    def test_higher_relative_volume_needs_twenty_prior_slots(self) -> None:
        from dataclasses import replace

        context = ContextScanner(SOURCE, ("doji", "high_volume@4h:1:0"))
        data = hours(484)
        data[-1] = Sample(replace(bar(483), volume=Decimal(80)), 3)
        events = detect(data, False, context=context)
        self.assertNotIn("high_volume@4h:1:0", events[-2].names)
        self.assertIn("high_volume@4h:1:0", events[-1].names)
