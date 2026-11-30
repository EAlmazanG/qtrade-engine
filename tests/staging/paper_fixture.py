import os
import sqlite3
import sys
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Never
from zipfile import ZipFile

from qtrade_adapters.kraken import load_hourly
from qtrade_runner.feed import Snapshot
from qtrade_runner.runner import Runner, load_config
from qtrade_runner.venue import Order, PaperVenue


class CrashAfterAccept(PaperVenue):
    def submit(self, order: Order) -> Never:
        super().submit(order)
        os._exit(73)


def main() -> None:
    phase = sys.argv[1]
    operations = Path(os.environ["QTRADE_OPS_DB"])
    paper = Path(os.environ["QTRADE_PAPER_DB"])
    if phase == "backup":
        with TemporaryDirectory() as temporary, ZipFile(sys.stdout.buffer, "w") as archive:
            for file in (operations, paper):
                snapshot = Path(temporary) / file.name
                with (
                    closing(sqlite3.connect(f"{file.as_uri()}?mode=ro", uri=True)) as source,
                    closing(sqlite3.connect(snapshot)) as target,
                ):
                    source.backup(target)
                archive.write(snapshot, file.name)
        return
    if phase == "restore":
        with TemporaryDirectory() as temporary:
            backup = Path(temporary) / "backup.zip"
            backup.write_bytes(sys.stdin.buffer.read())
            with ZipFile(backup) as archive:
                for file in (operations, paper):
                    with file.open("xb") as target:
                        target.write(archive.read(file.name))
                    with closing(sqlite3.connect(file)) as database:
                        assert database.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        return

    config = load_config(Path(os.environ["QTRADE_PAPER_CONFIG"]))
    venue = CrashAfterAccept if phase == "crash" else PaperVenue
    runner = Runner(operations, config, venue(paper, config.initial_cash))
    dataset = Path(__file__).with_name("hourly-backtest.csv").read_bytes()
    first, opening, _ = load_hourly(dataset, config.instrument, "kraken-ohlcvt").candles
    now = opening.opened_at + timedelta(
        seconds={
            "crash": 0,
            "recover": 15,
            "stale": 30,
            "ready": 45,
            "pause": 55,
            "restore-check": 65,
            "close": 75,
        }[phase]
    )
    if phase == "stale":
        runner.cycle(now, None)
    else:
        quote = Snapshot(first, opening.opened_at, opening.opening, Decimal("103"), now)
        runner.cycle(now, quote)
    if phase in {"recover", "restore-check"}:
        with closing(sqlite3.connect(paper)) as database:
            assert database.execute("SELECT COUNT(*) FROM paper_fills").fetchone() == (1,)


if __name__ == "__main__":
    main()
