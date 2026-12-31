from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.backtest import Candle
from qtrade_research.pattern_calibration import calibrate
from qtrade_research.pattern_capacity import capacity
from qtrade_research.pattern_lab import Event, Sample, minimum_blocks
from qtrade_research.pattern_pipeline import linked_replay, market, paired_context, replay
from qtrade_research.pattern_robustness import (
    Plan,
    block_effect,
    effect,
    evaluate,
    exit_test,
    forward,
    grouped_probability,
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


class PipelineTests(TestCase):
    def test_paired_paths_only_change_after_signal_and_split(self) -> None:
        planted = market(0, "planted", 200)
        reversal = market(0, "reversal", 200)
        self.assertEqual(planted[:141], reversal[:141])
        self.assertNotEqual(planted[141], reversal[141])
        for i, sample in enumerate(planted[:-2]):
            if sample.bar.opening == sample.bar.closing:
                self.assertGreater(planted[i + 2].bar.opening, planted[i + 1].bar.opening)
        self.assertEqual(market(0, "clustered", 200), market(0, "null", 200))

    def test_context_effect_requires_a_closed_second_bar_and_every_control(self) -> None:
        from qtrade_research.pattern_links import Link, readings

        context, hits = paired_context(0, 200)
        link = Link("SECOND", "1h", SOURCE, "doji@2h:1:0", 0)
        observed = {point.available for point in readings(link, context, lambda: None) if point.hit}
        self.assertEqual(observed, {context[i].bar.closed_at for i in hits if i >= 41})
        self.assertTrue(all(i % 2 == 1 for i in hits))
        planted = market(0, "planted", 200, context_hits=hits)
        neutral = market(0, "null", 200)
        for i in range(198):
            event = planted[i].bar.opening == planted[i].bar.closing
            expected = 27 if event and i in hits else -3
            self.assertAlmostEqual(
                forward(planted, i, 1) - forward(neutral, i, 1), expected, places=5
            )
        report = linked_replay(0, "planted", 4)
        self.assertEqual(report["family"], 328)
        self.assertEqual(len(report["validation"]), 3)
        self.assertFalse(report["review_ready"])

    def test_planted_response_must_survive_validation(self) -> None:
        planted = replay(0, "planted")
        reversal = replay(0, "reversal")
        self.assertEqual(planted["discovery"], reversal["discovery"])
        self.assertEqual(planted["doji_long"], "stable")
        self.assertEqual(reversal["doji_long"], "unconfirmed")


class CapacityTests(TestCase):
    def test_minimum_history_inverts_both_matching_bounds(self) -> None:
        for source in (SOURCE, "pattern-daily"):
            for plan in (None, Plan((1, 50), True, False, 100, 200)):

                def checks(size: int, source: str = source, plan: Plan | None = plan) -> list:
                    return capacity(source, {"A": size}, (), 1, plan, ())["checks"]

                for i, row in enumerate(checks(100)):
                    minimum = row["minimum_bars"]
                    if minimum is None:
                        self.assertIsNone(row["additional_bars"])
                        self.assertFalse(checks(1000000)[i]["feasible"])
                        continue
                    below = checks(minimum - 1)[i]
                    self.assertFalse(below["feasible"])
                    self.assertEqual(below["additional_bars"], 1)
                    self.assertTrue(checks(minimum)[i]["feasible"])
                    self.assertEqual(checks(minimum + 1)[i]["additional_bars"], 0)

    def test_smallest_context_limits_both_partitions_after_aggregation_and_warmup(self) -> None:
        from qtrade_research.pattern_links import Link

        links = [Link("B", "1h", SOURCE, "doji@2h:1:0", 0), Link("C", "1h", SOURCE, "doji", 0)]
        plan = Plan((1,), False, False, 100, 200)
        # One joint observation and seven controls per pair in both partitions.
        minimum = (2 * 30 * 8 + 20) * 2
        for bars in (minimum - 1, minimum):
            result = capacity(SOURCE, {"A": 500000}, ("doji",), 1, plan, links, [bars, 500000])
            self.assertEqual(result["contexts"][0]["minimum_bars"], minimum)
            self.assertEqual(result["contexts"][0]["additional_bars"], minimum - bars)
            check = result["checks"][0]
            self.assertEqual(check["feasible"], bars == minimum)
            self.assertEqual(check["review_feasible"], bars == minimum)

    def test_corrected_sign_boundary_and_native_limits(self) -> None:
        self.assertEqual(minimum_blocks(409), 14)
        self.assertEqual(minimum_blocks(410), 15)
        plan = Plan((1, 5, 10, 20, 50), True, False, 100, 200)
        daily = capacity("pattern-daily", {"A": 16351}, (), 1, plan, ())
        self.assertEqual(daily["minimum_blocks"], 18)
        self.assertEqual(daily["checks"][0]["max_pairs"], 19)
        self.assertFalse(daily["checks"][0]["feasible"])
        spot = capacity("pattern-spot-daily", {"A/EUR": 4845}, (), 1, plan, ())
        self.assertEqual(spot["checks"][0]["block"], 365)
        self.assertEqual(spot["checks"][0]["max_blocks"], 4)
        self.assertEqual(spot["checks"][5]["embargo"], 148 * 7)
        hourly = capacity("kraken-ohlcvt", {"A": 15678, "B": 100000}, (), 1, plan, ())
        self.assertEqual(hourly["minimum_blocks"], 20)
        self.assertFalse(hourly["checks"][0]["feasible"])
        self.assertTrue(hourly["checks"][5]["feasible"])
        row = hourly["checks"][5]
        self.assertLess(row["max_groups"], hourly["minimum_blocks"])
        size = 100000 + row["review_additional_bars"]
        for n, groups in ((size - 1, 19), (size, 20)):
            bound = capacity("kraken-ohlcvt", {"A": n, "B": n}, (), 1, plan, ())
            self.assertEqual(bound["checks"][0]["max_groups"], groups)

    def test_bound_matches_non_overlapping_controls(self) -> None:
        for h in (1, 5, 10, 20, 50):
            width = 144 + 2 * h
            for block in (252, 365, 720, 7800):
                size = 2 * block + width - 1
                events = [
                    Event(
                        frozenset({"doji"}) if i % block % width == h + 142 else frozenset(),
                        (0, "up"),
                        0,
                    )
                    for i in range(size)
                ]
                pairs = match(fixture(size), events, h, block, 140, (), lambda: None)
                self.assertEqual(len(pairs[("doji", "none")]), 2 * (block // width))


class RobustnessTests(TestCase):
    def test_grouped_directions_preserve_gaps_and_drop_ties(self) -> None:
        totals = {0: 2.0, 4: -2.0, 5: 1.0, 9: -4.0, 20: 2.0}
        result = block_effect(totals, Counter(totals.keys()), 20, 1, 316)
        self.assertEqual((result.wins, result.blocks), (3, 5))
        self.assertEqual((result.grouped.wins, result.grouped.blocks), (1, 2))
        self.assertIsNone(result.adjusted)

    def test_shared_cost_changes_profitability_but_not_matched_evidence(self) -> None:
        totals = dict.fromkeys(range(30), 10.0)
        counts = Counter(totals.keys())
        free = block_effect(totals, counts, 300, 0, 316)
        expensive = block_effect(totals, counts, 300, 11, 316)
        self.assertEqual(replace(free, net=-1), expensive)
        self.assertTrue(free.passes())
        self.assertFalse(expensive.passes())
        self.assertEqual(free.grouped.blocks, 6)

    def test_grouped_check_requires_every_control_and_enough_groups(self) -> None:
        def positive(size: int):
            totals = dict.fromkeys(range(size), 10.0)
            return block_effect(totals, Counter(totals.keys()), size * 10, 1, 316)

        good = positive(70)
        self.assertAlmostEqual(grouped_probability([good] * 6, 316) or 0, 632 / 2**14)
        self.assertIsNone(grouped_probability([good, positive(65)], 316))
        reversed_sign = replace(good, grouped=replace(good.grouped, wins=0))
        self.assertEqual(grouped_probability([good, reversed_sign], 316), 1.0)

    def test_seeded_calibration_counts_families_once(self) -> None:
        report = calibrate(8, 42)
        self.assertEqual(report, calibrate(8, 42))
        counts = report["counts"]
        assert isinstance(counts, dict)
        for scenario in ("independent", "clustered"):
            self.assertLessEqual(
                counts[scenario + "_confirmed"], counts[scenario + "_any_adjusted"]
            )
            self.assertLessEqual(counts[scenario + "_any_adjusted"], counts[scenario + "_any_raw"])
            self.assertLessEqual(counts[scenario + "_any_raw"], 8)
        self.assertGreater(counts["clustered_any_adjusted"], counts["independent_any_adjusted"])
        self.assertGreater(counts["planted"], counts["reversal"])
        with self.assertRaises(ValueError):
            calibrate(0, 42)
        self.assertEqual(counts["planted_guarded"], 0)
        long_counts = calibrate(2, 42, 5)["counts"]
        assert isinstance(long_counts, dict)
        self.assertEqual(long_counts["planted_guarded"], 2)
        self.assertEqual(long_counts["reversal_guarded"], 0)
        with self.assertRaises(ValueError):
            calibrate(1, 42, 2)

    def test_signed_returns_and_uncertain_exit_order(self) -> None:
        data = fixture(10)
        for sign in (-1, 1):
            self.assertEqual(exit_test(data, 0, 1, sign, PLAN), (-100, "ambiguous"))
            value = effect(data, [(0, 5)], 1, 720, sign, 8, 1)
            self.assertAlmostEqual(value.net or 0, sign * 10000 / 101 - 8)
            self.assertIsNone(value.adjusted)
        data[2] = replace(data[2], bar=replace(data[2].bar, opening=Decimal(95), low=Decimal(94)))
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
            select_pairs(fixture(12), {("a", "none"): pairs, ("b", "none"): pairs}, 1, shared),
            [],
        )

    def test_future_changes_do_not_select_pairs(self) -> None:
        data = fixture(3000)

        def search() -> object:
            return evaluate(data, SOURCE, (), PLAN, 8, 316, lambda: None)[0]["searched"]

        before = search()
        data[2100:] = [replace(x, bar=replace(x.bar, volume=Decimal(999))) for x in data[2100:]]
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

        def grades(cost: int, family: int = 316) -> list[str]:
            with patch("qtrade_research.pattern_robustness.scan_frame", return_value=events):
                panels = evaluate(
                    data,
                    SOURCE,
                    (),
                    replace(PLAN, horizons=(1,), auto_pairs=False),
                    cost,
                    family,
                    lambda: None,
                )
                rows = panels[0]["rows"]
                assert isinstance(rows, list)
                return [r["grade"] for r in rows]

        self.assertEqual(grades(10, 100000000), ["limited", "limited"])
        self.assertEqual(grades(10), ["stable", "unconfirmed"])
        self.assertEqual(grades(60), ["sensitive", "unconfirmed"])
        for i in range(720 * 70 + 202, len(data), 720):
            data[i] = replace(data[i], bar=replace(data[i].bar, opening=Decimal(99)))
        self.assertEqual(grades(10), ["unconfirmed", "unconfirmed"])


class LinkedTests(TestCase):
    def test_external_closes_are_used_once_and_never_early(self) -> None:
        from qtrade_research.pattern_links import Link, align

        target = fixture(120)
        context = fixture(120)
        link = Link("SECOND", "1h", SOURCE, "doji@4h:1:0", 240)

        def run() -> list[Event]:
            events = [Event(frozenset({"doji"}), (x.slot, "up"), 0) for x in target]
            align(target, events, [(link, context)], lambda: None)
            return events

        before = run()
        self.assertEqual(
            [i for i, e in enumerate(before) if e.context[1] != "unknown"],
            list(range(83, 120, 4)),
        )
        self.assertEqual(dict(before[83].evidence)[link.key], target[83].bar.closed_at)
        context[99] = replace(context[99], bar=replace(context[99].bar, closing=Decimal(104)))
        self.assertEqual(before[:99], run()[:99])
        context[89] = replace(context[89], reset=True)
        self.assertTrue(all(x.context[1] == "unknown" for x in run()[89:]))

    def test_stale_readings_are_not_negative_controls(self) -> None:
        from qtrade_research.pattern_links import Link, align

        data = fixture(40)
        external = [
            replace(
                x,
                bar=replace(
                    x.bar,
                    opened_at=x.bar.opened_at - timedelta(minutes=1),
                    closed_at=x.bar.closed_at - timedelta(minutes=1),
                ),
            )
            for x in data
        ]
        for age, expected in [(0, 0), (1, 20)]:
            link = Link("SECOND", "1h", SOURCE, "doji", age)
            events = [Event(frozenset(), (0, "up"), 0)] * len(data)
            align(data, events, [(link, external)], lambda: None)
            self.assertEqual(sum(link.key in e.names for e in events), expected)

    def test_joint_requires_every_control_and_period(self) -> None:
        from qtrade_research.pattern_robustness import joint_probability

        data = fixture(300)
        good = effect(data, [(i + 7, i + 5) for i in range(0, 280, 7)], 1, 7, 1, 0, 316)
        self.assertLess(joint_probability([good] * 6) or 0, 0.05)
        self.assertEqual(joint_probability([good, replace(good, adjusted=0.07)]), 0.07)
        self.assertIsNone(joint_probability([good, replace(good, adjusted=None)]))
        self.assertEqual(joint_probability([good, replace(good, wins=0)]), 1)

    def test_joint_effect_uses_target_returns_and_loses_confirmation_on_reversal(
        self,
    ) -> None:
        from unittest.mock import patch

        from qtrade_research.pattern_links import Link, Reading

        plan = Plan((1,), False, False, 100, 200)
        data = fixture(720 * 250)
        link = Link("OTHER", "1h", SOURCE, "doji", 0)
        events = [Event(frozenset(), (0, "up"), 0)] * len(data)
        flags = set()
        for start in range(0, len(data), 720):
            for j in (20, 40, 60, 220):
                i = start + j
                if j in (40, 220):
                    events[i] = Event(frozenset({"doji"}), (0, "up"), 0)
                if j in (60, 220):
                    flags.add(i)
                for k, price in [(i + 1, 100), (i + 2, 101 if j == 220 else 100)]:
                    bar = replace(data[k].bar, opening=Decimal(price), low=Decimal(90))
                    data[k] = replace(data[k], bar=bar)

        def run(blocks: int, calendar_verified=True, direction="long"):
            size = blocks * 720
            stream = (Reading(x.bar.closed_at, i in flags) for i, x in enumerate(data[:size]))
            with (
                patch(
                    "qtrade_research.pattern_robustness.scan_frame",
                    return_value=events[:size],
                ),
                patch("qtrade_research.pattern_links.readings", return_value=stream),
            ):
                reports = evaluate(
                    data[:size],
                    SOURCE,
                    ("doji",),
                    plan,
                    8,
                    328,
                    lambda: None,
                    [(link, [])],
                    calendar_verified=calendar_verified,
                )
                return next(row for row in reports[0]["rows"] if row["side"] == direction)

        short = run(100)
        self.assertEqual(short["grade"], "stable")
        self.assertFalse(short["review_ready"])
        self.assertIsNone(short["grouped_adjusted"])
        self.assertLess(short["joint_adjusted"], 0.05)
        complete = run(250)
        self.assertTrue(complete["review_ready"])
        self.assertFalse(run(250, calendar_verified=False)["review_ready"])
        self.assertLess(complete["grouped_adjusted"], 0.05)
        for k in range(720 * 175 + 222, len(data), 720):
            data[k] = replace(data[k], bar=replace(data[k].bar, opening=Decimal(99)))
        reversed_result = run(250)
        self.assertFalse(reversed_result["review_ready"])
        self.assertEqual(reversed_result["grade"], "unconfirmed")
        self.assertEqual(reversed_result["joint_adjusted"], 1)
        for k in range(222, 720 * 175, 720):
            data[k] = replace(data[k], bar=replace(data[k].bar, opening=Decimal(99)))
        short_signal = run(250, direction="short")
        self.assertEqual(short_signal["grade"], "stable")
        self.assertLess(short_signal["grouped_adjusted"], 0.05)
        self.assertFalse(short_signal["review_ready"])
