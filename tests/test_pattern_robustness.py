from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import Candle
from qtrade_research.pattern_lab import Event, Sample
from qtrade_research.pattern_robustness import (
    Plan,
    effect,
    evaluate,
    exit_test,
    match,
    median_interval,
    overlap,
    scan_frame,
    select_pairs,
)


def fixture(n: int) -> list[Sample]:
    start = datetime(2023, 1, 1, tzinfo=UTC)
    bars = []
    for i in range(n):
        t = start + timedelta(hours=i)
        price = 100 + i % 7
        bars.append(
            Sample(
                Candle(
                    t,
                    t + timedelta(hours=1),
                    *map(Decimal, (price, price + 3, price - 3, price, 10)),
                ),
                i % 24,
            )
        )
    return bars


PLAN = Plan((1, 5), False, True, 100, 200)
SOURCE = "kraken-ohlcvt"


class RobustnessTests(TestCase):
    def test_signed_returns_and_uncertain_exit_order(self) -> None:
        data = fixture(10)
        for sign in (-1, 1):
            self.assertEqual(exit_test(data, 0, 1, sign, PLAN), (-100, "ambiguous"))
            value = effect(data, [(0, 5)], 1, 720, sign, 8, 1)
            self.assertAlmostEqual(value.net or 0, sign * 10000 / 101 - 8)
            self.assertIsNone(value.adjusted)
        data[2] = replace(
            data[2], bar=replace(data[2].bar, opening=Decimal(95), low=Decimal(94))
        )
        self.assertAlmostEqual(
            exit_test(data, 0, 2, 1, replace(PLAN, stop=400, target=500))[0],
            -60000 / 101,
        )

    def test_median_interval_and_consistent_blocks(self) -> None:
        self.assertIsNone(median_interval([1] * 5))
        self.assertEqual(median_interval([2.0] * 12), (2.0, 2.0))
        data = fixture(300)
        pairs = [(i + 7, i + 5) for i in range(0, 280, 7)]
        self.assertTrue(effect(data, pairs, 1, 7, 1, 0, 316).passes())
        self.assertFalse(effect(data, pairs, 1, 7, -1, 0, 316).passes())

    def test_higher_frame_excludes_open_bars(self) -> None:
        data = fixture(650)
        events = scan_frame(data, SOURCE, "4h", (), lambda: None)
        self.assertTrue(any(x.names for x in events))
        self.assertTrue(all(i % 4 == 3 for i, e in enumerate(events) if e.names))

    def test_overlap_excludes_duplicate_pairs(self) -> None:
        events = [Event(frozenset({"a", "b"}), (0, "up"), 0)] * 10
        shared = overlap(events, lambda: None)
        pairs = [(7, 5)] * 3
        self.assertEqual(
            select_pairs(
                fixture(12), {("a", "none"): pairs, ("b", "none"): pairs}, 1, shared
            ),
            [],
        )

    def test_future_changes_do_not_select_pairs(self) -> None:
        data = fixture(3000)

        def search() -> object:
            return evaluate(data, SOURCE, (), PLAN, 8, 316, lambda: None)[0]["searched"]

        before = search()
        data[2100:] = [
            replace(x, bar=replace(x.bar, volume=Decimal(999))) for x in data[2100:]
        ]
        self.assertEqual(before, search())

    def test_matching_excludes_any_return_beyond_slice(self) -> None:
        data = fixture(300)
        events = [Event(frozenset(), (0, "up"), 0)] * 300
        events[-2] = Event(frozenset({"doji"}), (0, "up"), 0)
        self.assertFalse(match(data, events, 1, 720, 140, (), lambda: None))

    def test_budget_and_family(self) -> None:
        with self.assertRaises(ValueError):
            replace(PLAN, all_frames=True, horizons=tuple(range(1, 11))).validate(
                SOURCE, (), [1000000]
            )
        self.assertEqual(
            replace(PLAN, auto_pairs=False).family(SOURCE, (), 2, 3), 79 * 2 * 2 * 3 * 4
        )

    def test_strong_signal_must_survive_later_blocks_and_costs(self) -> None:
        from unittest.mock import patch

        data = fixture(720 * 100)
        events = [Event(frozenset(), (0, "up"), 0)] * len(data)
        for i in range(200, len(data), 720):
            events[i] = Event(frozenset({"doji"}), (0, "up"), 0)
            for offset, price in [(58, 100), (59, 100), (1, 100), (2, 101)]:
                x = data[i + offset]
                data[i + offset] = replace(
                    x,
                    bar=replace(
                        x.bar,
                        opening=Decimal(price),
                        high=Decimal(110),
                        low=Decimal(90),
                    ),
                )

        def grades(cost: int) -> list[str]:
            with patch(
                "qtrade_research.pattern_robustness.scan_frame", return_value=events
            ):
                panels = evaluate(
                    data,
                    SOURCE,
                    (),
                    replace(PLAN, horizons=(1,), auto_pairs=False),
                    cost,
                    316,
                    lambda: None,
                )
                rows = panels[0]["rows"]
                assert isinstance(rows, list)
                return [r["grade"] for r in rows]

        self.assertEqual(grades(10), ["stable", "unconfirmed"])
        self.assertEqual(grades(60), ["sensitive", "unconfirmed"])
        for i in range(720 * 70 + 202, len(data), 720):
            data[i] = replace(data[i], bar=replace(data[i].bar, opening=Decimal(99)))
        self.assertEqual(grades(10), ["unconfirmed", "unconfirmed"])
