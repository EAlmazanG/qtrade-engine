import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from qtrade_adapters.kraken import load_hourly
from qtrade_research.experiment_batch import run_prepared_batch
from qtrade_research.experiment_spec import Budget, parse_experiment
from qtrade_research.kraken_history import partition_history
from qtrade_research.kraken_rolling import merge_snapshots
from qtrade_research.pattern_coverage import coverage, segmented_samples
from qtrade_research.pattern_pipeline import market
from qtrade_research.pattern_robustness import scan_frame

START = datetime(2026, 1, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)
CONFIG = Path(__file__).parent / "fixtures" / "walk-forward.json"


def _rows(*offsets: int) -> bytes:
    return "".join(
        f"{int((START + offset * HOUR).timestamp())},100,105,95,101,12,8\n" for offset in offsets
    ).encode()


def _rest_snapshot(*offsets: int, count: int = 2, price: str = "100") -> bytes:
    rows = [
        [int((START + offset * HOUR).timestamp()), price, "105", "95", "101", "100", "12", count]
        for offset in offsets
    ]
    return json.dumps({"error": [], "result": {"XXBTZEUR": rows, "last": rows[-1][0]}}).encode()


class KrakenHistoryTest(TestCase):
    def test_coverage_excludes_short_runs_and_restarts_at_each_gap(self) -> None:
        raw = _rows(*range(720), *range(721, 1440), *range(1441, 2162))
        samples = segmented_samples("BTC/EUR", raw, START, START + 2161 * HOUR)
        self.assertEqual(len(samples), 1440)
        self.assertEqual([i for i, x in enumerate(samples) if x.reset], [0, 720])
        self.assertEqual(samples[720].bar.opened_at, START + 1441 * HOUR)
        for frame in ("base", "2h"):
            events = scan_frame(samples, "kraken-ohlcvt", frame, (), lambda: None)
            self.assertNotEqual(events[719].segment, events[720].segment)
            self.assertEqual(events[720].context[1], "unknown")

    def test_matched_patterns_can_fail_the_block_requirement(self) -> None:
        checks = coverage(market(0, "null", 1440), 21)
        self.assertEqual(len(checks), 35)
        self.assertTrue(all(row["both_periods"] == 0 for row in checks))
        self.assertGreater(checks[0]["discovery"]["matched"], 0)

    def test_rest_extension_preserves_exact_overlap_and_excludes_current_bar(self) -> None:
        first = _rest_snapshot(0, 1, 2)
        second = _rest_snapshot(1, 2, 3)
        merged, manifest = merge_snapshots([first, second], "BTC/EUR")
        self.assertEqual(merge_snapshots([second, first], "BTC/EUR"), (merged, manifest))
        self.assertEqual(manifest["bar_count"], 3)
        self.assertEqual(manifest["repeated_closed_rows"], 1)
        self.assertEqual(manifest["last_closed_at"], START + 3 * HOUR)
        with ZipFile(BytesIO(merged)) as archive:
            rows = archive.read("XBTEUR_60.csv")
            self.assertEqual(sha256(rows).hexdigest(), manifest["sha256"])
            self.assertEqual([row.split(b",")[-1] for row in rows.splitlines()], [b"2"] * 3)
            self.assertEqual(len(load_hourly(rows, "BTC/EUR", "kraken-ohlcvt").candles), 3)
        with self.assertRaisesRegex(ValueError, "OHLCVT conflict"):
            merge_snapshots([first, _rest_snapshot(1, 2, 3, count=3)], "BTC/EUR")
        with self.assertRaisesRegex(ValueError, "shared closed hour"):
            merge_snapshots([first, _rest_snapshot(2, 3, 4)], "BTC/EUR")
        with self.assertRaisesRegex(ValueError, "No observed trades"):
            merge_snapshots([first, _rest_snapshot(1, 2, 3, count=0)], "BTC/EUR")

    def test_batch_matches_all_pattern_bars_and_resets_before_replay(self) -> None:
        raw = _rows(*range(30), 32, 33, *range(36, 66))
        output = BytesIO()
        with ZipFile(output, "w") as archive:
            partition_history({"BTC/EUR": raw}, START, START + 66 * HOUR, 1, archive)
        spec = parse_experiment(json.loads(CONFIG.read_bytes()))

        digest = sha256(raw).hexdigest()

        def replay(*, volume=12, extra_reset=False, source=digest):
            patterns = BytesIO()
            with ZipFile(patterns, "w") as archive:
                archive.writestr(
                    "metadata.json",
                    json.dumps(
                        {
                            "format": "pattern-hourly",
                            "symbol": "BTC/EUR",
                            "source": "fixture",
                            "sha256": source,
                        }
                    ),
                )
                rows = []
                for line in raw.decode().splitlines():
                    stamp = int(line.split(",")[0])
                    offset = (stamp - int(START.timestamp())) // 3600
                    reset = offset in (0, 32, 36) or (extra_reset and offset == 2)
                    size = volume if offset == 32 else 12
                    rows.append(f"{stamp},{stamp + 3600},100,105,95,101,{size},{int(reset)}")
                archive.writestr("bars.csv", "\n".join(rows))
            return run_prepared_batch(
                output.getvalue(),
                "BTC/EUR",
                spec,
                Budget(42, 10000),
                pattern_archive=patterns.getvalue(),
            )

        result = replay()
        verified = result["identity"]["pattern_history"]
        self.assertEqual((verified["matched_bars"], verified["matched_segments"]), (62, 3))
        self.assertEqual(len(result["segments"]), 2)
        with self.assertRaisesRegex(ValueError, "sources differ"):
            replay(source="0" * 64)
        with self.assertRaisesRegex(ValueError, "histories differ"):
            replay(volume=11)
        with self.assertRaisesRegex(ValueError, "histories differ"):
            replay(extra_reset=True)

    def test_batch_checks_total_budget_and_resets_at_each_segment(self) -> None:
        interval = BytesIO()
        raw = _rows(*range(30), 32, 33, *range(36, 66))
        with ZipFile(interval, "w") as archive:
            partition_history({"BTC/EUR": raw}, START, START + 66 * HOUR, 1, archive)
        bundle = interval.getvalue()
        spec = parse_experiment(json.loads(CONFIG.read_bytes()))
        with self.assertRaisesRegex(ValueError, "aggregate replay or bar budget"):
            run_prepared_batch(bundle, "BTC/EUR", spec, Budget(41, 10_000))
        with TemporaryDirectory() as work:
            location = Path(work) / "prepared.zip"
            location.write_bytes(bundle)
            args = [
                sys.executable,
                "-m",
                "qtrade_research.experiments",
                "run-batch",
                "--archive",
                str(location),
                "--instrument",
                "BTC/EUR",
                "--config",
                str(CONFIG),
                "--max-replays",
                "42",
                "--max-bar-work",
                "10000",
                "--segment-notional",
                "500",
            ]
            encoded = subprocess.check_output(args)
            self.assertEqual(encoded, subprocess.check_output(args))
            gated = subprocess.check_output([*args, "--minimum-retained-coverage", "0.9"])
            gated_result = json.loads(gated)
            self.assertEqual(gated_result["identity"]["minimum_retained_coverage"], "0.9")
            self.assertEqual(
                gated_result["coverage"],
                {
                    "scheduled_hours": 66,
                    "shared_hours": 62,
                    "retained_hours": 60,
                    "scheduled_validation_hours": 36,
                },
            )
            blocked = subprocess.run(
                [*args, "--minimum-retained-coverage", "0.92"], capture_output=True, check=False
            )
            self.assertEqual(blocked.returncode, 2)
            self.assertFalse(blocked.stdout)
            self.assertIn("60 of 66 scheduled hours", json.loads(blocked.stderr)["error"])
        result = json.loads(encoded)
        self.assertNotIn("coverage", result)
        self.assertNotEqual(gated_result["batch_id"], result["batch_id"])
        self.assertEqual(result["planned_replays"], 42)
        self.assertEqual(result["skipped"][0]["reason"], "insufficient_bars")
        self.assertEqual(len(result["segments"]), 2)
        self.assertEqual(
            [segment["report"]["folds"][0]["training_opened_at"] for segment in result["segments"]],
            [START.isoformat(), (START + 36 * HOUR).isoformat()],
        )
        for segment in result["segments"]:
            parameters = segment["report"]["identity"]["specification"]["parameters"]
            self.assertEqual(Decimal(parameters["order_quantity"]), Decimal(5))
        altered = BytesIO()
        with ZipFile(interval) as source, ZipFile(altered, "w") as destination:
            for name in source.namelist():
                member = source.read(name)
                if name.endswith(".csv"):
                    member = member.replace(b",100,", b",101,")
                destination.writestr(name, member)
        with self.assertRaisesRegex(ValueError, "digest does not match"):
            run_prepared_batch(altered.getvalue(), "BTC/EUR", spec, Budget(42, 10_000))

    def test_partitions_shared_hours_and_preserves_every_original_trade_count(self) -> None:
        interval = BytesIO()
        sources = {"ETH/EUR": _rows(0, 1, 3, 5, 6, 7), "BTC/EUR": _rows(0, 1, 2, 3, 5, 6, 7, 8)}
        with ZipFile(interval, "w") as archive:
            manifest = partition_history(sources, START, START + 8 * HOUR, 2, archive)
        self.assertEqual(manifest["missing_common_hours"], 2)
        with ZipFile(interval) as archive:
            report = json.loads(archive.read("manifest.json"))
            self.assertEqual([row["missing_hours"] for row in report["sources"]], [1, 2])
            self.assertEqual([row["bar_count"] for row in report["segments"]], [2, 1, 3])
            self.assertEqual([len(row["files"]) for row in report["segments"]], [2, 0, 2])
            later = report["segments"][-1]
            self.assertEqual(later["last_closed_at"], (START + 8 * HOUR).isoformat())
            for record in later["files"]:
                raw = archive.read(record["member"])
                self.assertEqual(raw, _rows(5, 6, 7))
                self.assertEqual(sha256(raw).hexdigest(), record["sha256"])
                self.assertEqual(
                    len(load_hourly(raw, record["instrument"], "kraken-ohlcvt").candles), 3
                )

    def test_duplicate_input_cannot_replace_the_output(self) -> None:
        with TemporaryDirectory() as work:
            root = Path(work)
            source, output = root / "XBTEUR_60.csv", root / "study.zip"
            args = [
                sys.executable,
                "-m",
                "qtrade_research.kraken_history",
                "--series",
                "BTC/EUR",
                str(source),
                "--start",
                START.isoformat(),
                "--end",
                (START + 3 * HOUR).isoformat(),
                "--output",
                str(output),
            ]
            source.write_bytes(_rows(0, 0, 1))
            invalid = subprocess.run(args, capture_output=True, check=False)
            self.assertEqual(invalid.returncode, 2)
            self.assertIn(b"Duplicate or out-of-order", invalid.stderr)
            self.assertFalse(output.exists())
            source.write_bytes(_rows(0, 1, 2))
            subprocess.run(args, capture_output=True, check=True)
            existing = output.read_bytes()
            source.write_bytes(_rows(0, 1))
            self.assertEqual(subprocess.run(args, capture_output=True, check=False).returncode, 2)
            self.assertEqual(output.read_bytes(), existing)
