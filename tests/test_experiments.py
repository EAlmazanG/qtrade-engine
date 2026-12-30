import json
import subprocess
import sys
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from qtrade_engine.backtest import ShareExecutionCosts
from qtrade_research.backtest import encode_json
from qtrade_research.block_bootstrap import DRAWS, grid_excess_test
from qtrade_research.evaluation_ledger import record_evaluation, reserve_final
from qtrade_research.experiment import (
    ExperimentReport,
    _aggregate,
    digest,
    plan_folds,
    run_experiment,
)
from qtrade_research.experiment_spec import (
    WindowPlan,
    parse_experiment,
    parse_scenario,
    stress_duplicates,
)
from qtrade_research.fixed_grid import compare_fixed_grid
from qtrade_research.fold_uncertainty import diagnose_folds
from qtrade_research.holdout import evaluate_final, freeze_candidate
from qtrade_research.paper_candidate import prepare

FIXTURES = Path(__file__).parent / "fixtures"
DATA = FIXTURES / "walk-forward-hourly.csv"
HOLDOUT = FIXTURES / "walk-forward-holdout.csv"
CONFIG = FIXTURES / "walk-forward.json"


class ExperimentTest(TestCase):
    def run_model(self, raw: bytes = DATA.read_bytes()) -> ExperimentReport:
        return run_experiment(
            raw, "BTC/EUR", "kraken-ohlcvt", parse_experiment(json.loads(CONFIG.read_bytes()))
        )

    def test_execution_shocks_keep_caps_and_detect_equivalent_friction(self) -> None:
        spread = {"name": "wide", "component": "spread", "add_bps": "10"}
        slip = {"name": "slower", "component": "slippage", "add_bps": "5"}
        base = ShareExecutionCosts(*map(Decimal, ("0", "1", "2", "3", "0.1", "50")))
        self.assertEqual(parse_scenario(spread).apply(base), replace(base, spread_bps=Decimal(12)))
        self.assertEqual(parse_scenario(slip).apply(base), replace(base, slippage_bps=Decimal(8)))
        config = json.loads(CONFIG.read_bytes())
        config["stress"] = [spread, slip, {"name": "same", "multiplier": "1"}]
        spec = parse_experiment(config)
        self.assertEqual(stress_duplicates(spec), {"same": "base", "wide": "slower"})
        report = run_experiment(DATA.read_bytes(), "BTC/EUR", "kraken-ohlcvt", spec)
        self.assertEqual(asdict(report.decision)["duplicate_scenarios"], stress_duplicates(spec))
        config["parameters"]["costs"] = dict.fromkeys(config["parameters"]["costs"], "0")
        config["stress"] = [{"name": "double", "multiplier": "2"}]
        self.assertEqual(stress_duplicates(parse_experiment(config)), {"double": "base"})
        for bad in [
            {**spread, "component": "fees"},
            {**slip, "add_bps": "0"},
            {**spread, "multiplier": "1"},
        ]:
            with self.assertRaises(ValueError):
                parse_scenario(bad)

    def test_freeze_and_replay_preserve_execution_shock(self) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["stress"] = [{"name": "slow", "component": "slippage", "add_bps": "5"}]
        spec = parse_experiment(config)
        raw = DATA.read_bytes()
        report = run_experiment(raw, "BTC/EUR", "kraken-ohlcvt", spec)
        saved = json.loads(encode_json(asdict(report)))
        frozen = freeze_candidate(saved, research_data=raw, research_spec=spec)
        self.assertEqual(frozen["candidate"]["stress"], config["stress"])
        evaluated = evaluate_final(HOLDOUT.read_bytes(), "kraken-ohlcvt", frozen)
        self.assertEqual(evaluated["stress"][0]["scenario"], "slow")

    def test_uncertainty_gate_rejects_unstable_excess_under_cost_stress(self) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["rules"].update(
            validation_minimum_folds=12,
            validation_minimum_fills=4,
            validation_minimum_excess_folds=3,
            final_minimum_bars=6,
            final_minimum_fills=2,
        )
        aggregate = parse_experiment(config)
        config["rules"]["validation_minimum_excess_lower_95"] = "0"
        gated = parse_experiment(config)
        original = self.run_model()
        template = original.folds[0]

        def folds(stressed_returns):
            reports = []
            for stressed in stressed_returns:
                comparisons = []
                for comparison, net in zip(
                    template.validation, (Decimal("0.02"), stressed), strict=True
                ):
                    strategy, benchmark = comparison.strategy, comparison.benchmark
                    assert strategy.metrics and benchmark.metrics
                    comparisons.append(
                        replace(
                            comparison,
                            strategy=replace(
                                strategy, metrics=replace(strategy.metrics, net_return=net)
                            ),
                            benchmark=replace(
                                benchmark, metrics=replace(benchmark.metrics, net_return=Decimal(0))
                            ),
                        )
                    )
                reports.append(replace(template, validation=tuple(comparisons)))
            return reports

        stable = folds([Decimal("0.02")] * 12)
        unstable = folds([Decimal("0.02")] * 8 + [Decimal("-0.02")] * 4)
        self.assertEqual(_aggregate(stable, gated)[2], Decimal(100))
        self.assertEqual(_aggregate(unstable, aggregate)[2], Decimal(100))
        _, _, candidate, decision = _aggregate(unstable, gated)
        self.assertIsNone(candidate)
        self.assertEqual({issue.scenario for issue in decision.failures}, {"double_costs"})
        self.assertEqual({issue.block_length for issue in decision.failures}, {2, 3})
        self.assertTrue(
            all(issue.code == "lower" and issue.upper_95 is not None for issue in decision.failures)
        )
        boundary = replace(
            gated, rules=replace(gated.rules, validation_minimum_excess_lower_95=Decimal("0.02"))
        )
        _, _, candidate, decision = _aggregate(stable, boundary)
        self.assertIsNone(candidate)
        self.assertEqual([issue.actual for issue in decision.failures], [Decimal("0.02")] * 2)
        self.assertIsNone(_aggregate(stable[:-1], gated)[2])
        config["rules"]["validation_minimum_folds"] = 11
        with self.assertRaisesRegex(ValueError, "validation_minimum_folds"):
            parse_experiment(config)

    def test_decision_preserves_decimal_boundaries_and_missing_windows(self) -> None:
        report = self.run_model()
        original = report.identity.specification
        spec = replace(original, rules=replace(original.rules, maximum_drawdown=Decimal("0.1")))
        fold = report.folds[0]
        base, stress = fold.validation
        assert base.strategy.metrics and base.benchmark.metrics
        metrics = replace(base.strategy.metrics, max_drawdown=Decimal("0.10000000000000001"))
        high = replace(base, strategy=replace(base.strategy, metrics=metrics))
        _, _, candidate, decision = _aggregate([replace(fold, validation=(high, stress))], spec)
        self.assertIsNone(candidate)
        (issue,) = decision.windows[0].validation["base"]
        self.assertEqual(
            (issue.code, issue.actual, issue.limit),
            ("drawdown", metrics.max_drawdown, Decimal("0.1")),
        )
        tied = replace(base, benchmark=replace(base.benchmark, metrics=base.strategy.metrics))
        _, _, candidate, decision = _aggregate([replace(fold, validation=(tied, stress))], spec)
        self.assertIsNone(candidate)
        self.assertEqual(decision.failures[0].code, "excess")
        self.assertEqual(decision.failures[0].actual, decision.failures[0].limit)
        _, _, candidate, decision = _aggregate([replace(fold, validation=(), selected=None)], spec)
        self.assertIsNone(candidate)
        self.assertEqual(decision.failures[0].code, "missing")

    def test_exit_estimates_follow_each_window_and_cost_scenario(self) -> None:
        report = self.run_model()
        base, stress = report.folds[0].validation
        assert base.strategy.metrics and base.benchmark.metrics and stress.benchmark.metrics
        flat = base.strategy.metrics
        self.assertEqual(flat.terminal.closed_trades, 1)
        self.assertEqual(flat.terminal.exit_cost, 0)
        self.assertEqual(flat.terminal.liquidation_return, flat.net_return)
        held = base.benchmark.metrics
        self.assertEqual(held.fills, 1)
        self.assertEqual(held.terminal.closed_trades, 0)
        self.assertEqual(held.terminal.quantity, 2)
        self.assertEqual(held.terminal.mark, 90)
        self.assertEqual(held.terminal.exit_cost, Decimal("1.18"))
        self.assertEqual(held.terminal.liquidation_return, Decimal("-0.0425011"))
        self.assertEqual(stress.benchmark.metrics.terminal.exit_cost, Decimal("2.36"))
        self.assertIsNone(held.pending_side)

    def test_pending_sale_does_not_cross_the_validation_boundary(self) -> None:
        raw = DATA.read_bytes().replace(b"1767283200,116,116,95,95,", b"1767283200,116,116,95,105,")
        original = self.run_model(raw)
        changed = self.run_model(
            raw.replace(b"1767290400,90,90,90,90,", b"1767290400,50,50,50,50,")
        )
        first = original.folds[0].validation[0].strategy
        self.assertEqual(first, changed.folds[0].validation[0].strategy)
        assert first.metrics
        self.assertEqual(first.metrics.pending_side, "sell")
        self.assertEqual(first.metrics.fills, 1)
        self.assertEqual(first.metrics.terminal.closed_trades, 0)
        self.assertEqual(first.metrics.terminal.quantity, 2)
        self.assertEqual(first.metrics.terminal.exit_cost, Decimal("1.18"))

    def test_verified_freeze_accepts_only_complete_current_or_legacy_metrics(self) -> None:
        report = json.loads(encode_json(self.run_model()))
        spec = parse_experiment(json.loads(CONFIG.read_bytes()))
        raw = DATA.read_bytes()
        previous = {key: value for key, value in report.items() if key != "decision"}
        self.assertEqual(
            freeze_candidate(previous, research_data=raw, research_spec=spec),
            freeze_candidate(previous),
        )
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            freeze_candidate({**report, "decision": {}}, research_data=raw, research_spec=spec)
        first = report["folds"][0]["validation"][0]["benchmark"]["metrics"]
        first["terminal"]["exit_cost"] = "0"
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            freeze_candidate(report, research_data=raw, research_spec=spec)
        del first["terminal"]
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            freeze_candidate(report, research_data=raw, research_spec=spec)
        del report["decision"]
        for fold in report["folds"]:
            trials = list(fold["trials"])
            for pair in fold["validation"]:
                trials.extend([pair["strategy"], pair["benchmark"]])
            for trial in trials:
                trial["metrics"].pop("terminal", None)
                del trial["metrics"]["pending_side"]
        expected = freeze_candidate(report)
        self.assertEqual(freeze_candidate(report, research_data=raw, research_spec=spec), expected)
        first["net_return"] = "0"
        with self.assertRaisesRegex(ValueError, "does not reproduce"):
            freeze_candidate(report, research_data=raw, research_spec=spec)

    def test_selection_returns_benchmark_and_attempts_are_reproducible(self) -> None:
        report = self.run_model()
        self.assertEqual(report, self.run_model())
        self.assertEqual(len(report.folds), 4)
        self.assertEqual(report.replays, 28)
        self.assertEqual(report.planned_bar_work, 240)
        self.assertEqual(report.proposed_threshold, 100)
        base, stressed = report.folds[0].validation
        self.assertIsNotNone(base.strategy.metrics)
        self.assertIsNotNone(base.benchmark.metrics)
        self.assertIsNotNone(stressed.strategy.metrics)
        assert base.strategy.metrics and base.benchmark.metrics and stressed.strategy.metrics
        self.assertEqual(base.strategy.metrics.net_return, Decimal("0.02145612"))
        self.assertEqual(base.benchmark.metrics.net_return, Decimal("-0.0413211"))
        self.assertLess(stressed.strategy.metrics.net_return, base.strategy.metrics.net_return)
        self.assertEqual(base.strategy.metrics.exposure, Decimal("0.5"))
        self.assertEqual(report.folds[0].trials[-1].status, "rejected")

    def test_aggregate_protocol_preserves_zero_trade_folds_and_rejects_stress_failures(
        self,
    ) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["rules"].update(
            validation_minimum_folds=4,
            validation_minimum_fills=4,
            validation_minimum_excess_folds=3,
            final_minimum_bars=6,
            final_minimum_fills=2,
        )
        specification = parse_experiment(config)
        original = self.run_model()
        first = original.folds[0]
        idle = []
        for comparison in first.validation:
            metrics = comparison.strategy.metrics
            assert metrics is not None
            idle.append(
                replace(
                    comparison,
                    strategy=replace(
                        comparison.strategy,
                        metrics=replace(metrics, net_return=Decimal(0), fills=0),
                    ),
                )
            )
        periods = (replace(first, validation=tuple(idle)), *original.folds[1:])
        self.assertIsNone(_aggregate(periods, original.identity.specification)[2])
        self.assertEqual(_aggregate(periods, specification)[2], Decimal(100))
        stress = idle[1]
        assert stress.strategy.metrics is not None
        loss = replace(stress.strategy.metrics, net_return=Decimal("-0.1"))
        failed = (
            replace(
                first,
                validation=(
                    idle[0],
                    replace(stress, strategy=replace(stress.strategy, metrics=loss)),
                ),
            ),
            *original.folds[1:],
        )
        self.assertIsNone(_aggregate(failed, specification)[2])

    def test_aggregate_rules_are_frozen_and_require_the_final_sample_length(self) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["rules"].update(
            validation_minimum_folds=4,
            validation_minimum_fills=4,
            validation_minimum_excess_folds=3,
            final_minimum_bars=6,
            final_minimum_fills=2,
        )
        raw = DATA.read_bytes()
        spec = parse_experiment(config)
        report = run_experiment(raw, "BTC/EUR", "kraken-ohlcvt", spec)
        self.assertTrue(report.identity.protocol.endswith("-aggregate-v1"))
        candidate = freeze_candidate(json.loads(encode_json(asdict(report))))
        self.assertEqual(
            candidate["candidate"]["rules"], json.loads(encode_json(asdict(spec.rules)))
        )
        accepted = evaluate_final(HOLDOUT.read_bytes(), "kraken-ohlcvt", candidate)
        self.assertTrue(accepted["accepted"])
        self.assertFalse(
            evaluate_final(
                b"\n".join(HOLDOUT.read_bytes().splitlines()[:5]) + b"\n",
                "kraken-ohlcvt",
                candidate,
            )["accepted"]
        )
        with TemporaryDirectory() as work:
            ledger = Path(work) / "evaluation.sqlite3"
            record_evaluation(ledger, accepted)
            paper = prepare(
                candidate, ledger, str(accepted["evaluation_id"]), Decimal(300), Decimal(100)
            )
            self.assertEqual(paper["threshold"], Decimal(100))

    def test_parallel_replay_preserves_order_identity_and_cancellation(self) -> None:
        from unittest.mock import patch

        from qtrade_research.experiment import ExperimentCancelledError
        from qtrade_research.parallel import worker_count

        spec = parse_experiment(json.loads(CONFIG.read_bytes()))
        calls = []
        args = (DATA.read_bytes(), "BTC/EUR", "kraken-ohlcvt", spec)
        with patch("qtrade_research.parallel.os.cpu_count", return_value=4):
            self.assertEqual(worker_count(0, spec, 4, 50), 1)
            self.assertEqual(worker_count(4, spec, 2, 50000), 2)
            large = replace(spec, windows=WindowPlan(150000, 1000, 0, 0))
            self.assertEqual(worker_count(4, large, 8, 2000000), 1)
            with self.assertRaises(ValueError):
                run_experiment(*args, workers=5)
            parallel = run_experiment(*args, workers=2, checkpoint=lambda: calls.append(1))
            self.assertEqual(encode_json(parallel), encode_json(self.run_model()))
            self.assertEqual(len(calls), parallel.replays)

            def cancel() -> None:
                raise ExperimentCancelledError

            with self.assertRaises(ExperimentCancelledError):
                run_experiment(*args, workers=2, checkpoint=cancel)

    def test_equity_parallel_windows_match_sequential_with_warmup(self) -> None:
        from unittest.mock import patch

        from qtrade_adapters.kraken import load_hourly
        from qtrade_engine.equity_replay import EquitySession
        from qtrade_research.backtest import EQUITY_DAILY_FORMAT
        from qtrade_research.experiment import identify, run_equity_experiment

        spec = parse_experiment(json.loads(CONFIG.read_bytes()))
        spec = replace(spec, windows=WindowPlan(10, 6, 1, 1))
        bars = load_hourly(DATA.read_bytes(), "BTC/EUR", "kraken-ohlcvt").candles
        start = datetime(2024, 1, 1, tzinfo=UTC)
        sessions = []
        for index, bar in enumerate(bars):
            opened = start + timedelta(days=index)
            candle = replace(bar, opened_at=opened, closed_at=opened + timedelta(hours=6))
            sessions.append(EquitySession(opened.date(), (candle,)))
        identity = identify("a" * 64, "AAPL", EQUITY_DAILY_FORMAT, spec)
        expected = run_equity_experiment(tuple(sessions), identity)
        with patch("qtrade_research.parallel.os.cpu_count", return_value=2):
            actual = run_equity_experiment(tuple(sessions), identity, workers=2)
        self.assertEqual(encode_json(expected), encode_json(actual))
        self.assertTrue(any(fold.validation for fold in actual.folds))

    def test_adjusted_diagnostic_accounts_for_searches_and_outlier_dependence(self) -> None:
        report = json.loads(encode_json(self.run_model()))
        original = report["folds"][0]
        width = report["identity"]["specification"]["windows"]["test_bars"]
        report["folds"] = []
        for i in range(16):
            fold = json.loads(json.dumps(original))
            fold["window"]["validation"].update(start=i * width, stop=(i + 1) * width)
            pair = fold["validation"][0]
            pair["benchmark"]["metrics"]["net_return"] = "0"
            pair["strategy"]["metrics"]["net_return"] = "0.01" if i % 2 else "0.02"
            report["folds"].append(fold)
        result = diagnose_folds(report, "base")
        self.assertEqual(result["family_size"], 2)
        self.assertTrue(result["selection"]["robust"])
        many = diagnose_folds(report, "base", searches=5000)
        self.assertEqual(many["selection"]["adjusted_p_value"], 1)
        self.assertFalse(many["selection"]["robust"])
        for fold in report["folds"]:
            fold["validation"][0]["strategy"]["metrics"]["net_return"] = "-0.001"
        self.assertIsNone(diagnose_folds(report, "base")["selection"])
        report["folds"][0]["validation"][0]["strategy"]["metrics"]["net_return"] = "0.5"
        outlier = diagnose_folds(report, "base")
        self.assertLess(outlier["selection"]["mean_without_best_fold"], 0)
        self.assertFalse(outlier["selection"]["robust"])
        with self.assertRaises(ValueError):
            diagnose_folds(report, "base", searches=0)

    def test_paired_diagnostic_refuses_small_and_incomplete_fold_samples(self) -> None:
        report = json.loads(encode_json(asdict(self.run_model())))
        small = diagnose_folds(report, "base")
        self.assertEqual(small["paired_fold_count"], 4)
        self.assertEqual(small["interval_unavailable_reason"], "insufficient_folds")
        self.assertEqual(small["intervals"], [])
        report["folds"][1]["validation"] = []
        missing = diagnose_folds(report, "base")
        self.assertEqual(missing["paired_fold_count"], 3)
        self.assertEqual(missing["interval_unavailable_reason"], "incomplete_paired_folds")
        self.assertIsNone(missing["mean_net_excess_return"])
        report["folds"][2]["window"]["validation"]["start"] -= 1
        with self.assertRaisesRegex(ValueError, "equally sized and contiguous"):
            diagnose_folds(report, "base")

    def test_paired_bootstrap_preserves_equal_excess_returns_and_cli_output(self) -> None:
        report = json.loads(encode_json(asdict(self.run_model())))
        example = report["folds"][0]
        width = report["identity"]["specification"]["windows"]["test_bars"]
        report["folds"] = []
        for index in range(13):
            fold = json.loads(json.dumps(example))
            fold["window"]["validation"] = {"start": width * index, "stop": width * (index + 1)}
            baseline = Decimal(index) / 100
            fold["validation"][0]["benchmark"]["metrics"]["net_return"] = str(baseline)
            fold["validation"][0]["strategy"]["metrics"]["net_return"] = str(
                baseline + Decimal("0.01")
            )
            report["folds"].append(fold)
        result = diagnose_folds(report, "base")
        self.assertEqual(result["mean_net_excess_return"], Decimal("0.01"))
        self.assertEqual(result["positive_excess_folds"], 13)
        self.assertEqual(
            result["intervals"],
            [
                {"block_length": length, "lower_95": Decimal("0.01"), "upper_95": Decimal("0.01")}
                for length in (2, 3)
            ],
        )
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "report.json"
            path.write_text(encode_json(report))
            output = subprocess.check_output(
                [sys.executable, "-m", "qtrade_research.experiments", "diagnose", "--report", path]
            )
            self.assertEqual(output.decode(), encode_json(result) + "\n")

    def test_walk_forward_does_not_train_on_its_scored_future(self) -> None:
        folds = plan_folds(48, WindowPlan(12, 6, 2, 3))
        for fold in folds:
            self.assertEqual(fold.validation.start - fold.training.stop, 2)
            self.assertEqual(fold.training.start - fold.training.warmup_start, 3)
            self.assertEqual(fold.validation.start - fold.validation.warmup_start, 3)
        for previous, following in pairwise(folds):
            self.assertEqual(previous.validation.stop, following.validation.start)

        rows = DATA.read_bytes().splitlines()
        row = rows[14].split(b",")
        rows[14] = b",".join([row[0], b"140", b"145", b"130", b"145", *row[5:]])
        original, changed = self.run_model(), self.run_model(b"\n".join(rows) + b"\n")
        self.assertEqual(original.folds[0].trials, changed.folds[0].trials)
        self.assertEqual(original.folds[0].selected, changed.folds[0].selected)
        self.assertNotEqual(original.folds[0].validation, changed.folds[0].validation)

    def test_joint_grid_bootstrap_preserves_shared_fold_dependence(self) -> None:
        zero = Decimal(0)
        winning = Decimal("0.02")
        same = [[winning, winning] for _ in range(12)]
        result = grid_excess_test(same)
        self.assertEqual(result["mean_net_excess_returns"], [winning, winning])
        self.assertEqual(
            [row["p_value"] for row in result["tests"]], [Decimal(1) / (DRAWS + 1)] * 2
        )
        mixed = [[winning, -winning] for _ in range(6)] + [[-winning, winning] for _ in range(6)]
        self.assertEqual(grid_excess_test(mixed)["best_mean_net_excess_return"], zero)
        single = grid_excess_test([[row[0]] for row in mixed])
        joint = grid_excess_test(mixed)
        self.assertTrue(
            all(
                a["p_value"] > b["p_value"]
                for a, b in zip(joint["tests"], single["tests"], strict=True)
            )
        )
        self.assertEqual(grid_excess_test(mixed), joint)
        different = grid_excess_test([[row[0], row[1] - Decimal("0.1")] for row in mixed])
        for test in different["tests"]:
            self.assertEqual(test["adjusted_p_values"][0], test["p_value"])
            self.assertEqual(test["adjusted_p_values"][1], 1)

    def test_fixed_grid_compares_all_settings_on_the_original_validation_windows(self) -> None:
        raw = DATA.read_bytes()
        specification = parse_experiment(json.loads(CONFIG.read_bytes()))
        original = self.run_model()
        saved = json.loads(encode_json(asdict(original)))
        output = compare_fixed_grid(raw, "BTC/EUR", "kraken-ohlcvt", specification, saved, "base")
        self.assertEqual(output["experiment_id"], original.experiment_id)
        self.assertEqual(output["replays"], 16)
        self.assertEqual(
            output["compounded_benchmark_return"], original.compounded_benchmark_return
        )
        report = json.loads(encode_json(output))
        for fixed, selected in zip(report["folds"], original.folds, strict=True):
            self.assertEqual(fixed["opened_at"], selected.validation_opened_at.isoformat())
            self.assertEqual(fixed["closed_at"], selected.validation_closed_at.isoformat())
            self.assertEqual(len(fixed["trials"]), 3)
            self.assertIn(
                json.loads(encode_json(asdict(selected.validation[0].strategy))),
                fixed["trials"],
            )
        self.assertNotIn("candidate_id", report)
        with self.assertRaisesRegex(ValueError, "original development data and configuration"):
            compare_fixed_grid(raw[:-1], "BTC/EUR", "kraken-ohlcvt", specification, saved, "base")
        with self.assertRaisesRegex(ValueError, "original development data and configuration"):
            compare_fixed_grid(raw, "ETH/EUR", "kraken-ohlcvt", specification, saved, "base")

    def test_fixed_grid_notional_uses_the_open_without_future_prices(self) -> None:
        specification = parse_experiment(json.loads(CONFIG.read_bytes()))

        def replay(raw: bytes, scenario: str, notional: str = "500") -> dict[str, object]:
            return compare_fixed_grid(
                raw,
                "BTC/EUR",
                "kraken-ohlcvt",
                specification,
                json.loads(encode_json(asdict(self.run_model(raw)))),
                scenario,
                window_notional=Decimal(notional),
            )

        raw = DATA.read_bytes()
        original = json.loads(encode_json(replay(raw, "base")))
        stressed = json.loads(encode_json(replay(raw, "double_costs")))
        self.assertEqual(original["quote_currency"], "EUR")
        self.assertEqual(Decimal(original["folds"][0]["order_quantity"]), Decimal("5.55555555"))
        self.assertEqual(
            [fold["order_quantity"] for fold in original["folds"]],
            [fold["order_quantity"] for fold in stressed["folds"]],
        )
        rows = raw.splitlines()
        row = rows[12].split(b",")
        rows[12] = b",".join([row[0], row[1], b"110", row[3], b"110", *row[5:]])
        changed = json.loads(encode_json(replay(b"\n".join(rows) + b"\n", "base")))
        self.assertEqual(
            original["folds"][0]["order_quantity"], changed["folds"][0]["order_quantity"]
        )
        self.assertNotEqual(original["folds"][0]["trials"], changed["folds"][0]["trials"])
        with self.assertRaisesRegex(ValueError, "positive and fit"):
            replay(raw, "base", "NaN")
        with self.assertRaisesRegex(ValueError, "too small"):
            replay(raw, "base", "0.00000001")

    def test_budget_and_failed_trial_are_enforced(self) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["budget"]["max_replays"] = 27
        with self.assertRaisesRegex(ValueError, "exceeds its budget"):
            run_experiment(DATA.read_bytes(), "BTC/EUR", "kraken-ohlcvt", parse_experiment(config))
        config["budget"]["max_replays"] = 100
        config["parameters"]["costs"]["commission_bps"] = "1e999999"
        report = run_experiment(
            DATA.read_bytes(), "BTC/EUR", "kraken-ohlcvt", parse_experiment(config)
        )
        self.assertIsNone(report.proposed_threshold)
        self.assertIn("failed", {trial.status for fold in report.folds for trial in fold.trials})

    def test_unaffordable_benchmark_cannot_qualify_a_proposal(self) -> None:
        config = json.loads(CONFIG.read_bytes())
        config["parameters"]["initial_cash"] = "210"
        config["rules"]["maximum_drawdown"] = "0.80"
        report = run_experiment(
            DATA.read_bytes(), "BTC/EUR", "kraken-ohlcvt", parse_experiment(config)
        )
        benchmark = report.folds[0].validation[0].benchmark
        self.assertEqual(benchmark.status, "rejected")
        self.assertEqual(benchmark.reason, "benchmark_entry_unavailable")
        self.assertIsNone(report.compounded_benchmark_return)
        self.assertIsNone(report.proposed_threshold)

    def test_final_evaluator_rejects_overlap_tampering_and_reused_period(self) -> None:
        report = json.loads(encode_json(asdict(self.run_model())))
        candidate = freeze_candidate(report)
        with self.assertRaisesRegex(ValueError, "after the research cutoff"):
            evaluate_final(DATA.read_bytes(), "kraken-ohlcvt", candidate)

        evaluated = evaluate_final(HOLDOUT.read_bytes(), "kraken-ohlcvt", candidate)
        self.assertTrue(evaluated["accepted"])
        for comparison in [evaluated, *evaluated["stress"]]:
            for side in ("strategy", "benchmark"):
                self.assertIn("terminal", comparison[side]["metrics"])
        self.assertEqual(evaluated["candidate_id"], candidate["candidate_id"])
        edited = json.loads(encode_json(candidate))
        edited["candidate"]["parameters"]["threshold"] = "101"
        with self.assertRaisesRegex(ValueError, "identity does not match"):
            evaluate_final(HOLDOUT.read_bytes(), "kraken-ohlcvt", edited)
        edited["candidate_id"] = digest(edited["candidate"])
        alternative = evaluate_final(HOLDOUT.read_bytes(), "kraken-ohlcvt", edited)
        with TemporaryDirectory() as scratch:
            ledger = Path(scratch) / "private.sqlite3"
            self.assertEqual(
                record_evaluation(ledger, evaluated), record_evaluation(ledger, evaluated)
            )
            evaluation_id = str(evaluated["evaluation_id"])
            paper = prepare(candidate, ledger, evaluation_id, Decimal(300), Decimal(100))
            self.assertEqual(paper["threshold"], Decimal(100))
            self.assertEqual(paper["costs"], candidate["candidate"]["parameters"]["costs"])
            self.assertEqual(
                paper["research_evidence"],
                {
                    "candidate_id": candidate["candidate_id"],
                    "evaluation_id": evaluation_id,
                    "source_experiment_id": report["experiment_id"],
                },
            )
            with self.assertRaisesRegex(ValueError, "exact candidate"):
                prepare(edited, ledger, evaluation_id, Decimal(300), Decimal(100))
            with self.assertRaisesRegex(ValueError, "risk limits"):
                prepare(candidate, ledger, evaluation_id, Decimal(300), Decimal(1000))
            rejected_ledger = ledger.with_name("rejected.sqlite3")
            record_evaluation(rejected_ledger, {**evaluated, "accepted": False})
            with self.assertRaisesRegex(ValueError, "does not accept"):
                prepare(candidate, rejected_ledger, evaluation_id, Decimal(300), Decimal(100))
            with self.assertRaisesRegex(ValueError, "previously evaluated window"):
                record_evaluation(ledger, alternative)

    def test_final_ledger_allows_one_attempt_even_when_candidate_is_rejected(self) -> None:
        report = json.loads(encode_json(asdict(self.run_model())))
        candidate = freeze_candidate(report)
        raw = HOLDOUT.read_bytes()
        flat = b"".join(
            row.split(b",", 1)[0] + b",100,100,100,100,12,8\n" for row in raw.splitlines()
        )
        rejected = evaluate_final(flat, "kraken-ohlcvt", candidate)
        self.assertFalse(rejected["accepted"])
        week_seconds = timedelta(days=7) // timedelta(seconds=1)
        later = b"".join(
            str(int(timestamp) + week_seconds).encode() + b"," + prices + b"\n"
            for timestamp, prices in (row.split(b",", 1) for row in raw.splitlines())
        )
        retry = evaluate_final(later, "kraken-ohlcvt", candidate)
        self.assertTrue(retry["accepted"])
        variant = json.loads(encode_json(candidate))
        variant["candidate"]["parameters"]["threshold"] = "101"
        variant["candidate_id"] = digest(variant["candidate"])
        same_study = evaluate_final(later, "kraken-ohlcvt", variant)
        with TemporaryDirectory() as scratch:
            ledger = Path(scratch) / "private.sqlite3"
            receipt = record_evaluation(ledger, rejected)
            for another in (retry, same_study):
                with self.assertRaisesRegex(ValueError, "already has a final evaluation"):
                    record_evaluation(ledger, another)
            self.assertEqual(receipt, record_evaluation(ledger, rejected))

    def test_freeze_can_verify_proposal_and_cutoff_from_original_replay(self) -> None:
        report = json.loads(encode_json(asdict(self.run_model())))
        config = parse_experiment(json.loads(CONFIG.read_bytes()))
        data = DATA.read_bytes()
        expected = freeze_candidate(report)
        with self.assertRaisesRegex(ValueError, "final training winner"):
            freeze_candidate({**report, "proposed_threshold": "120"})
        with self.assertRaisesRegex(ValueError, "original development data"):
            freeze_candidate(report, research_data=HOLDOUT.read_bytes())
        self.assertEqual(
            freeze_candidate(report, research_data=data, research_spec=config), expected
        )
        with self.assertRaisesRegex(ValueError, "original development data"):
            freeze_candidate(report, research_data=HOLDOUT.read_bytes(), research_spec=config)
        changed = json.loads(CONFIG.read_bytes())
        changed["budget"]["max_replays"] += 1
        with self.assertRaisesRegex(ValueError, "configuration does not match"):
            freeze_candidate(report, research_data=data, research_spec=parse_experiment(changed))
        with self.assertRaisesRegex(ValueError, "did not qualify"):
            freeze_candidate({**report, "proposed_threshold": "101"})
        for changes in (
            {"research_closed_at": "2025-01-01T00:00:00+00:00"},
            {"proposed_threshold": "120"},
        ):
            with self.assertRaisesRegex(ValueError, "does not reproduce"):
                freeze_candidate({**report, **changes}, research_data=data, research_spec=config)

    def test_final_reservation_is_immutable_and_binds_the_receipt(self) -> None:
        candidate = freeze_candidate(json.loads(encode_json(asdict(self.run_model()))))
        raw = HOLDOUT.read_bytes()
        times = [int(row.split(b",", 1)[0]) for row in raw.splitlines()]
        start = datetime.fromtimestamp(times[0], UTC)
        end = datetime.fromtimestamp(times[-1], UTC) + timedelta(hours=1)
        second = json.loads(encode_json(candidate))
        second["candidate"]["source_experiment_id"] = "0" * 64
        second["candidate_id"] = digest(second["candidate"])
        with TemporaryDirectory() as scratch:
            ledger = Path(scratch) / "private.sqlite3"
            frozen = Path(scratch) / "frozen.json"
            frozen.write_text(encode_json(candidate))
            command = [
                sys.executable,
                "-m",
                "qtrade_research.experiments",
                "reserve-final",
                "--candidate",
                str(frozen),
                "--ledger",
                str(ledger),
                "--source-format",
                "kraken-ohlcvt",
                "--start",
                start.isoformat(),
                "--end",
                end.isoformat(),
            ]
            reserved = json.loads(subprocess.check_output(command))
            self.assertEqual(
                reserve_final(ledger, candidate, "kraken-ohlcvt", start, end), reserved
            )
            with self.assertRaisesRegex(ValueError, "already has a reservation"):
                reserve_final(ledger, candidate, "kraken-ohlcvt", start, end + timedelta(hours=1))
            with self.assertRaisesRegex(ValueError, "existing final reservation"):
                reserve_final(ledger, second, "kraken-ohlcvt", start, end)
            with self.assertRaisesRegex(ValueError, "reserved candidate, format and interval"):
                record_evaluation(ledger, evaluate_final(raw, "kraken-ohlcvt", second))
            truncated = b"\n".join(raw.splitlines()[:-1])
            with self.assertRaisesRegex(ValueError, "reserved candidate, format and interval"):
                record_evaluation(ledger, evaluate_final(truncated, "kraken-ohlcvt", candidate))
            matching = evaluate_final(raw, "kraken-ohlcvt", candidate)
            result = json.loads(record_evaluation(ledger, matching))
            self.assertEqual(result["reservation_id"], reserved["reservation_id"])
            self.assertTrue(result["accepted"])
            self.assertEqual(json.loads(record_evaluation(ledger, matching)), result)
            self.assertEqual(
                prepare(candidate, ledger, result["evaluation_id"], Decimal(300), Decimal(100))[
                    "research_evidence"
                ]["evaluation_id"],
                result["evaluation_id"],
            )

    def test_cli_batch_is_byte_reproducible(self) -> None:
        command = [
            sys.executable,
            "-m",
            "qtrade_research.experiments",
            "run",
            "--data",
            str(DATA),
            "--config",
            str(CONFIG),
            "--instrument",
            "BTC/EUR",
            "--source-format",
            "kraken-ohlcvt",
        ]
        output = subprocess.check_output(command)
        self.assertEqual(output.rstrip(b"\n").decode(), encode_json(asdict(self.run_model())))
        self.assertEqual(output, subprocess.check_output(command))


def moving_fixture() -> tuple[bytes, dict[str, object]]:
    config = json.loads(CONFIG.read_bytes())
    del config["thresholds"]
    del config["parameters"]["threshold"]
    config["period_grid"] = [
        {"fast_period": 1, "slow_period": 2},
        {"fast_period": 1, "slow_period": 3},
    ]
    config["windows"] = {"training_bars": 20, "test_bars": 10, "gap_bars": 1, "warmup_bars": 2}
    prices = [108, 106, 91, 99, 121, 116, 84, 124, 93, 119] * 6
    raw = "".join(
        f"{1767258000 + i * 3600},{price},{price},{price},{price},10,1\n"
        for i, price in enumerate(prices)
    ).encode()
    return raw, config


class MovingAverageExperimentTest(TestCase):
    def test_selects_periods_from_training_and_freezes_the_result(self) -> None:
        raw, configuration = moving_fixture()
        spec = parse_experiment(configuration)
        original = run_experiment(raw, "BTC/EUR", "kraken-ohlcvt", spec)
        result = json.loads(encode_json(asdict(original)))
        self.assertEqual(result["proposed_periods"], {"fast_period": 1, "slow_period": 3})
        self.assertIsNone(result["proposed_threshold"])
        self.assertEqual(result["replays"], result["planned_replays"])
        first = result["folds"][0]
        self.assertEqual(
            first["window"]["validation"]["start"] - first["window"]["training"]["stop"], 1
        )

        rows = raw.splitlines()
        index = first["window"]["validation"]["start"]
        opened = rows[index].split(b",")[0]
        rows[index] = opened + b",160,160,160,160,10,1"
        changed = run_experiment(b"\n".join(rows), "BTC/EUR", "kraken-ohlcvt", spec)
        self.assertEqual(original.folds[0].trials, changed.folds[0].trials)
        self.assertNotEqual(original.folds[0].validation, changed.folds[0].validation)
        self.assertEqual(
            asdict(original.folds[0])["selected_periods"],
            asdict(changed.folds[0])["selected_periods"],
        )

        frozen = freeze_candidate(result)
        with self.assertRaisesRegex(ValueError, "after the research cutoff"):
            evaluate_final(raw, "kraken-ohlcvt", frozen)
        final_sample = b"\n".join(
            str(int(row.split(b",", 1)[0]) + 60 * 3600).encode() + b"," + row.split(b",", 1)[1]
            for row in raw.splitlines()[:12]
        )
        evaluated = evaluate_final(final_sample, "kraken-ohlcvt", frozen)
        self.assertEqual(evaluated["scored_candle_count"], 10)
        self.assertLess(evaluated["first_opened_at"], evaluated["scored_first_opened_at"])
        self.assertEqual(evaluated, evaluate_final(final_sample, "kraken-ohlcvt", frozen))

    def test_rejects_an_insufficient_warmup(self) -> None:
        _, configuration = moving_fixture()
        windows = configuration["windows"]
        assert isinstance(windows, dict)
        windows["warmup_bars"] = 1
        with self.assertRaisesRegex(ValueError, "longest slow period"):
            parse_experiment(configuration)
