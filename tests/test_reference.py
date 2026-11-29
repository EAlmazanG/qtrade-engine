import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

FIXTURE = Path(__file__).parent / "fixtures" / "next-bar-replay.json"


class ReferenceReplayTest(TestCase):
    def run_fixture(self, fixture: Path = FIXTURE) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "qtrade_engine", str(fixture)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cash_and_fills_match_manual_calculation(self) -> None:
        run = self.run_fixture()
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)["result"]
        self.assertEqual(result["cash"], "993")
        self.assertEqual(result["equity"], "993")
        self.assertEqual(result["units"], 0)
        self.assertEqual(
            [(fill["side"], fill["price"], fill["fee"]) for fill in result["fills"]],
            [("buy", "103", "1"), ("sell", "98", "1")],
        )
        self.assertEqual(result["fills"][0]["filled_at"], "2026-01-01T09:01:00+00:00")
        self.assertEqual(run.stdout, self.run_fixture().stdout)

    def test_future_prices_cannot_change_previous_fills(self) -> None:
        expected = json.loads(self.run_fixture().stdout)["result"]["fills"][0]
        scenario = json.loads(FIXTURE.read_text())
        scenario["bars"][-1]["opening"] = "91"
        scenario["bars"][-1]["closing"] = "66"

        with TemporaryDirectory() as directory:
            fixture = Path(directory) / "changed.json"
            fixture.write_text(json.dumps(scenario))
            result = self.run_fixture(fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["result"]["fills"][0], expected)

    def test_out_of_order_data_is_rejected(self) -> None:
        scenario = json.loads(FIXTURE.read_text())
        scenario["bars"].reverse()

        with TemporaryDirectory() as directory:
            fixture = Path(directory) / "invalid.json"
            fixture.write_text(json.dumps(scenario))
            result = self.run_fixture(fixture)
        self.assertEqual(result.returncode, 2)
        self.assertIn("must be ordered", json.loads(result.stderr)["error"])
