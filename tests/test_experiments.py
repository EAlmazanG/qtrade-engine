import json
import subprocess
import sys
from dataclasses import asdict
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from qtrade_research.backtest import encode_json
from qtrade_research.evaluation_ledger import record_evaluation
from qtrade_research.experiment import ExperimentReport, digest, plan_folds, run_experiment
from qtrade_research.experiment_spec import WindowPlan, parse_experiment
from qtrade_research.holdout import evaluate_final, freeze_candidate

FIXTURES = Path(__file__).parent / "fixtures"
DATA = FIXTURES / "walk-forward-hourly.csv"
HOLDOUT = FIXTURES / "walk-forward-holdout.csv"
CONFIG = FIXTURES / "walk-forward.json"


class ExperimentTest(TestCase):
    def run_model(self, raw: bytes = DATA.read_bytes()) -> ExperimentReport:
        return run_experiment(
            raw, "BTC/EUR", "kraken-ohlcvt", parse_experiment(json.loads(CONFIG.read_bytes()))
        )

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
            with self.assertRaisesRegex(ValueError, "previously evaluated window"):
                record_evaluation(ledger, alternative)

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
