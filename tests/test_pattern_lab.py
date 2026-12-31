from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import BacktestResult, Candle, ExecutionCosts, Position, run_backtest
from qtrade_engine.formations import formations
from qtrade_engine.scanner import EVENTS, PatternScanner, Setup
from qtrade_research.backtest import encode_json
from qtrade_research.pattern_lab import Event, Sample, compare, sign_probability, study

START = datetime(2020, 1, 1, tzinfo=UTC)


def bar(i: int, o: int = 100, c: int = 100, h: int = 101, low: int = 99) -> Candle:
    stamp = START + timedelta(hours=i)
    return Candle(
        stamp, stamp + timedelta(hours=1), *map(Decimal, (o, max(h, o, c), min(low, o, c), c, 10))
    )


class OneBarDoji:
    identifier = "test-one-bar-doji"
    version = 1

    def __init__(self) -> None:
        self.scanner = PatternScanner()

    def target_position(self, candle: Candle) -> Position:
        return 1 if "doji" in self.scanner.update(candle, slot=candle.opened_at.hour).events else 0


class PatternStudyTests(TestCase):
    def test_scanner_and_costed_replay_share_one_closed_signal(self) -> None:
        candles = [bar(i, c=101 + i % 2) for i in range(400)]
        candles[350] = bar(350)
        candles[352] = bar(352, o=110, c=101)
        report = study(
            [Sample(candle, candle.opened_at.hour) for candle in candles],
            "BTC/EUR",
            "kraken-ohlcvt",
            "a" * 64,
            horizons=(1,),
            cost_bps=Decimal(200),
        )
        result = next(row for row in report["results"] if row.pattern == "doji")
        self.assertEqual((result.occurrences, result.pairs), (1, 1))
        self.assertEqual(result.examples[0]["signal"], candles[350].closed_at.isoformat())

        def replay() -> BacktestResult:
            return run_backtest(
                candles,
                OneBarDoji(),
                ExecutionCosts(*map(Decimal, (0, 1, 0, 0))),
                initial_cash=Decimal(1000),
                order_quantity=Decimal(1),
            )

        trade = replay()
        entry, exit_fill = trade.fills
        self.assertEqual(entry.signal.available_at, candles[350].closed_at)
        self.assertEqual(entry.filled_at, candles[351].opened_at)
        self.assertEqual(exit_fill.filled_at, candles[352].opened_at)
        self.assertEqual((trade.gross_pnl, trade.total_cost, trade.net_pnl), (10, 2, 8))
        self.assertEqual(result.mean_net_bps, 800)
        self.assertEqual(result.mean_net_bps, trade.net_pnl * 10000 / entry.price)
        candles[352] = bar(352, o=80, c=101)
        changed = replay()
        self.assertEqual(changed.fills[0], entry)
        self.assertEqual(changed.signals, trade.signals)
        self.assertEqual(changed.net_pnl, -22)

    def test_strict_next_open_nonoverlap_censoring_and_cost(self) -> None:
        data = [Sample(bar(i, 110 if i == 6 else 100, h=500 if i == 6 else 101)) for i in range(12)]
        events = [
            Event(frozenset({"doji"}) if i in (4, 5, 11) else frozenset(), (None, "up"), 0)
            for i in range(12)
        ]
        row = compare(data, events, 1, 5, 12, 1, embargo=0)[0]
        self.assertEqual((row.occurrences, row.censored, row.pairs), (3, 1, 1))
        self.assertEqual((row.mean_net_bps, row.control_bps, row.excess_bps), (995, -5, 1000))
        self.assertEqual(row.favorable_bps, 100)
        self.assertEqual(row.status, "insufficient")
        self.assertIsNone(row.adjusted_p)

    def test_direction_multiple_testing_and_null(self) -> None:
        self.assertAlmostEqual(sign_probability(12, 12), 2 / 4096)
        for move, expected in [(5, "positive"), (-5, "negative"), (0, "insufficient")]:
            data = [Sample(bar(i, 100 + move if i % 10 == 6 else 100)) for i in range(400)]
            events = [
                Event(frozenset({"doji"}) if i % 10 == 4 else frozenset(), (None, "up"), 0)
                for i in range(400)
            ]
            row = compare(data, events, 1, 3, 20, 316, embargo=0)[0]
            self.assertEqual((row.status, row.pairs), (expected, 40))
            if move:
                self.assertAlmostEqual(row.adjusted_p, 316 * 2 / 2**20)
                self.assertEqual(
                    compare(data, events, 1, 3, 20, 1000000, embargo=0)[0].status, "limited"
                )

    def test_matching_excludes_regime_slot_and_segment_changes(self) -> None:
        data = [Sample(bar(i)) for i in range(10)]
        for wrong in [
            Event(frozenset(), (1, "up"), 1),
            Event(frozenset(), (0, "down"), 1),
            Event(frozenset(), (0, "up"), 0),
        ]:
            events = [wrong] * 10
            events[5] = Event(frozenset({"doji"}), (0, "up"), 1)
            events[6:] = [Event(frozenset(), (0, "up"), 1)] * 4
            self.assertEqual(compare(data, events, 1, 0, 10, 1, embargo=0)[0].pairs, 0)

    def test_replay_determinism_and_no_future_revision(self) -> None:
        samples = [Sample(bar(i, 100 + i % 7, 100 + i % 9)) for i in range(250)]

        def replay() -> str:
            return encode_json(study(samples, "TEST", "test", "abc", cost_bps=Decimal(0)))

        self.assertEqual(replay(), replay())
        scanner = PatternScanner()
        first = [scanner.update(s.bar) for s in samples]
        scanner.update(bar(250, 300))
        other = PatternScanner()
        self.assertEqual(first, [other.update(s.bar) for s in samples])
        self.assertTrue(all(x.events.issubset(EVENTS) for x in first))
        self.assertEqual(len(set(EVENTS)), 79)

    def test_flat_bars_warmup_and_session_reset(self) -> None:
        scanner = PatternScanner()
        for i in range(50):
            state = scanner.update(bar(i, h=100, low=100), slot=0)
            self.assertNotIn("doji", state.events)
        self.assertEqual(state.measures.atr, 0)
        self.assertIsNone(state.measures.percentile_b)
        self.assertEqual(state.measures.relative_volume, 1)
        self.assertEqual(scanner.update(bar(50, 150, 150, 150, 150), slot=0).measures.vwap, 150)

    def test_channel_excludes_current_and_indicators_are_seeded(self) -> None:
        scanner = PatternScanner()
        readings = [scanner.update(bar(i, 100 + i, 100 + i, 101 + i, 99 + i)) for i in range(60)]
        self.assertEqual(readings[14].measures.atr, 2)
        self.assertEqual(readings[27].measures.adx, 100)
        self.assertEqual(readings[-1].measures.macd, 7)
        self.assertEqual(readings[-1].measures.efficiency, 1)
        self.assertEqual(readings[-1].measures.histogram, 0)
        state = scanner.update(bar(60, 163, 165))
        self.assertEqual(state.measures.channel_high, 160)
        self.assertIn("channel_up", state.events)

    def test_grouped_shapes_and_frozen_retest(self) -> None:
        samples = [bar(i) for i in range(3)] + [bar(3, 110, 90), bar(4, 92, 95), bar(5, 96, 112)]
        labels = formations(samples, Decimal(10))
        self.assertTrue({"morning_star", "three_inside_up"} <= labels)
        scanner = PatternScanner()
        scanner.pending["up"] = Setup("break", 1, 10, Decimal("100.2"), Decimal("99.8"))
        events: set[str] = set()
        scanner._resolve(11, bar(11, 100, 101), events)
        self.assertEqual(events, {"retest_up"})
        self.assertFalse(scanner.pending)

    def test_control_ends_before_the_detection_window(self) -> None:
        data = [Sample(bar(i)) for i in range(200)]
        events = [
            Event(frozenset({"doji"}) if i == 160 else frozenset(), (None, "up"), 0)
            for i in range(200)
        ]
        row = compare(data, events, 5, 0, 200, 1)[0]
        self.assertEqual(row.pairs, 1)
        self.assertEqual(row.examples[0]["control"], data[13].bar.closed_at.isoformat())
        self.assertEqual(compare(data, events, 5, 0, 200, 1, embargo=155)[0].pairs, 0)

    def test_combination_requires_incremental_effect_on_common_events(self) -> None:
        from qtrade_research.pattern_lab import compare_joint, shortlist

        names = ("doji", "high_volume")
        for single, accepted in [(100, True), (110, False)]:
            data = [Sample(bar(i, {3: single, 8: 110}.get(i % 12, 100))) for i in range(480)]
            masks = {1: names[:1], 2: names[1:], 6: names}
            events = [Event(frozenset(masks.get(i % 12, ())), (None, "up"), 0) for i in range(480)]
            rows = compare_joint(data, events, 1, 1, 24, 328, names, embargo=0)
            self.assertEqual([x.comparator for x in rows], ["none", *names])
            self.assertEqual([x.pairs for x in rows], [40] * 3)
            self.assertEqual(len(shortlist(rows)), int(accepted))
            self.assertEqual(len({x.examples[0]["signal"] for x in rows}), 1)
            costly = compare_joint(data, events, 1, 1200, 24, 328, names, embargo=0)
            self.assertFalse(shortlist(costly))

    def test_no_partial_matches_and_no_comparison_across_resets(self) -> None:
        from qtrade_research.pattern_lab import compare_joint, contrasts

        names = ("doji", "high_volume")
        self.assertEqual(len(contrasts(names + ("ema_up",))), 7)
        self.assertEqual(len(contrasts(names + ("ema_up", "macd_up"))), 9)
        data = [Sample(bar(i)) for i in range(12)]
        for segment in (0, 1):
            masks = {1: names[:1], 6: names}
            events = [
                Event(frozenset(masks.get(i, ())), (None, "up"), segment if i >= 6 else 0)
                for i in range(12)
            ]
            rows = compare_joint(data, events, 1, 1, 12, 328, names, embargo=0)
            self.assertFalse(any(x.pairs for x in rows))
            self.assertEqual(rows[1].eligible_controls, 1 - segment)
            self.assertEqual(rows[2].eligible_controls, 0)
