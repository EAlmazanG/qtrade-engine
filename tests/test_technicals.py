from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from unittest import TestCase

from qtrade_engine.backtest import Candle
from qtrade_engine.indicators import ExponentialMean, WilderRSI
from qtrade_engine.patterns import CandlePatterns
from qtrade_engine.structure import MarketStructure
from qtrade_engine.technicals import MultiTimeframe, Technicals

START = datetime(2026, 1, 1, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
FIVE = MINUTE * 5


def bar(
    i: int, opening: int, close: int | None = None, high: int | None = None, low: int | None = None
) -> Candle:
    start = START + i * MINUTE
    end = opening if close is None else close
    return Candle(
        start,
        start + MINUTE,
        Decimal(opening),
        Decimal(high or max(opening, end)),
        Decimal(low or min(opening, end)),
        Decimal(end),
        Decimal(1),
    )


def tools() -> Technicals:
    return Technicals(sma=(2, 3), ema=(3,), rsi=(2,), structure=MarketStructure(1, 1))


class TechnicalTest(TestCase):
    def test_seed_and_wilder_smoothing(self) -> None:
        detector = tools()
        readings = [detector.update(bar(i, x)) for i, x in enumerate((10, 12, 10, 14))]
        self.assertEqual([r.sma[2] for r in readings], [None, 11, 11, 12])
        self.assertEqual(
            [r.rsi[2] for r in readings],
            [None, None, 50, Decimal("83.33333333333333333333333333333333")],
        )
        ema = ExponentialMean(3)
        self.assertEqual([ema.update(Decimal(x)) for x in (2, 4, 6, 10)], [None, None, 4, 7])

    def test_rsi_boundaries(self) -> None:
        for end, expected in [(9, 0), (10, 50), (11, 100)]:
            rsi = WilderRSI(1)
            self.assertIsNone(rsi.update(Decimal(10)))
            self.assertEqual(rsi.update(Decimal(end)), expected)

    def test_single_and_grouped_shapes(self) -> None:
        cases = {
            "doji": [(10, 10, 12, 8)],
            "hammer_shape": [(10, 11, 11, 8)],
            "inverted_hammer_shape": [(10, 11, 13, 10)],
            "bullish_marubozu": [(8, 12)],
            "bearish_marubozu": [(12, 8)],
            "inside_bar": [(9, 12), (10, 11)],
            "outside_bar": [(10, 11), (9, 12)],
            "bullish_engulfing": [(12, 10), (9, 13)],
            "bearish_engulfing": [(10, 12), (13, 9)],
            "three_white_soldiers": [(10, 12), (11, 13), (12, 14)],
            "three_black_crows": [(14, 12), (13, 11), (12, 10)],
        }
        for name, prices in cases.items():
            with self.subTest(name=name):
                detector = CandlePatterns()
                history = [detector.update(bar(i, *values)) for i, values in enumerate(prices)]
                self.assertIn(name, history[-1])
                self.assertTrue(all(name not in earlier for earlier in history[:-1]))

    def test_pivot_is_delayed_and_ties_are_ignored(self) -> None:
        detector = MarketStructure(1, 2)
        states = [detector.update(bar(i, x)) for i, x in enumerate((10, 15, 12, 11, 11, 12, 13))]
        self.assertFalse(any(s.confirmed for s in states[:3]))
        (peak,) = states[3].confirmed
        self.assertEqual((peak.side, peak.price), ("resistance", 15))
        self.assertEqual(peak.occurred_at, START + 2 * MINUTE)
        self.assertEqual(peak.available_at, START + 4 * MINUTE)
        self.assertFalse(any(s.confirmed for s in states[4:]))

    def test_levels_lines_and_breakouts(self) -> None:
        detector = MarketStructure(1, 1, tolerance_bps=100)
        states = [
            detector.update(bar(i, x))
            for i, x in enumerate((105, 100, 110, 101, 110, 105, 99, 112))
        ]
        support, resistance = states[5].levels
        self.assertEqual((support.price, support.touches), (Decimal("100.5"), 2))
        self.assertEqual(resistance.price, 110)
        line = next(line for line in states[5].lines if line.start.side == "support")
        self.assertEqual(line.slope, Decimal("0.5"))
        self.assertEqual(line.price_at(5), 102)
        self.assertEqual(states[6].levels, (resistance,))
        self.assertEqual(states[7].levels, ())
        self.assertFalse(any(line.start.side == "resistance" for line in states[7].lines))

    def test_partial_frames_gaps_and_freshness(self) -> None:
        frames = MultiTimeframe(MINUTE, {MINUTE: tools, FIVE: tools})
        for i in range(2, 9):
            self.assertNotIn(FIVE, frames.update(bar(i, i)))
        reading = frames.update(bar(9, 9))[FIVE]
        self.assertEqual(
            reading.candle, Candle(START + FIVE, START + 2 * FIVE, *map(Decimal, (5, 9, 5, 9, 5)))
        )
        self.assertNotIn(FIVE, frames.update(bar(10, 10)))
        self.assertEqual(frames.latest(FIVE), reading)
        self.assertIsNone(frames.update(bar(12, 12))[MINUTE].sma[2])
        self.assertIsNone(frames.latest(FIVE))
        for i in (13, 14):
            self.assertNotIn(FIVE, frames.update(bar(i, i)))
        with self.assertRaises(ValueError):
            frames.update(bar(14, 14))

    def test_custom_anchor_and_independent_patterns(self) -> None:
        frames = MultiTimeframe(MINUTE, {MINUTE: tools, FIVE: tools}, anchor=START + MINUTE)
        for i in range(1, 11):
            result = frames.update(bar(i, 12, 10) if i <= 5 else bar(i, 9, 13))
        self.assertIn("bullish_engulfing", result[FIVE].patterns)
        self.assertNotIn("bullish_engulfing", result[MINUTE].patterns)
        self.assertEqual(result[FIVE].sma[2], Decimal("11.5"))
        self.assertEqual(result[MINUTE].sma[2], 13)

    def test_future_changes_and_decimal_context_do_not_affect_prefix(self) -> None:
        def replay(final: int) -> list:
            frames = MultiTimeframe(MINUTE, {MINUTE: tools, FIVE: tools})
            return list(
                frames.stream(
                    bar(i, x) for i, x in enumerate((10, 12, 10, 14, 9, 14, 9, 8, 7, final))
                )
            )

        original = replay(20)
        with localcontext() as context:
            context.prec = 4
            self.assertEqual(original, replay(20))
            self.assertEqual(original[:-1], replay(1)[:-1])

    def test_invalid_inputs(self) -> None:
        for period in (0, -1, True):
            with self.assertRaises(ValueError):
                Technicals(ema=(period,))
        with self.assertRaises(ValueError):
            MultiTimeframe(MINUTE * 2, {FIVE: tools})
        with self.assertRaises(ValueError):
            MultiTimeframe(FIVE, {FIVE: tools}).update(bar(0, 10))
        with self.assertRaises(ValueError):
            MarketStructure(right=0)
        single = tools()
        single.update(bar(1, 11))
        with self.assertRaises(ValueError):
            single.update(bar(0, 10))
