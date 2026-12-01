import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from qtrade_adapters.kraken import load_hourly
from qtrade_research.kraken_history import partition_history

START = datetime(2026, 1, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)


def _rows(*offsets: int) -> bytes:
    return "".join(
        f"{int((START + offset * HOUR).timestamp())},100,105,95,101,12,8\n" for offset in offsets
    ).encode()


class KrakenHistoryTest(TestCase):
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
