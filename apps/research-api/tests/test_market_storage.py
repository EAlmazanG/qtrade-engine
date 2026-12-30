import asyncio
import gzip
import json
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic.config import Config
from qtrade_adapters.kraken import load_hourly
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.settings import get_settings
from app.modules.datasets.backfill import backfill
from app.modules.datasets.catalog import record_trading_rules
from app.modules.datasets.model import DatasetRecord, SnapshotRecord, TradingRulesRecord
from app.modules.datasets.router import _register
from app.modules.datasets.storage import open_market_reader, read_dataset
from app.modules.runs.chart import _adjusted, chart

API = Path(__file__).resolve().parents[1]
SOURCE = "kraken-ohlc-rest"
INSTRUMENT = "BTC/EUR"
DATA = json.dumps(
    {
        "error": [],
        "result": {
            "last": 3600,
            "XXBTZEUR": [
                [0, "1.000000000000000000000000001", "2", "1", "1.5", "1", "1e-30", 1],
                [3600, "1.5", "2", "1", "1.5", "1", "1", 1],
            ],
        },
    }
).encode()


def migrate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Config, str]:
    url = f"sqlite:///{tmp_path / 'research.sqlite3'}"
    monkeypatch.setattr(get_settings(), "database_url", url)
    config = Config(str(API / "alembic.ini"))
    config.set_main_option("script_location", str(API / "alembic"))
    return config, url


def test_upgrade_resumes_legacy_dataset_and_detects_corruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, url = migrate(tmp_path, monkeypatch)
    command.upgrade(config, "20261130_03")
    expected = load_hourly(DATA, INSTRUMENT, SOURCE)
    digest = sha256(DATA).hexdigest()
    identifier = sha256(f"{INSTRUMENT}\n{SOURCE}\n{digest}".encode()).hexdigest()
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                """INSERT INTO research_datasets
                   (id,sha256,instrument,source_format,candle_count,
                    first_opened_at,last_closed_at,payload)
                   VALUES (:id,:sha,'BTC/EUR','kraken-ohlc-rest',1,
                           '1970-01-01T00:00:00+00:00','1970-01-01T01:00:00+00:00',:raw)"""
            ),
            {"id": identifier, "sha": digest, "raw": DATA},
        )
        connection.execute(
            text(
                """INSERT INTO research_runs
                   (id,dataset_id,status,created_at,parameters,manifest)
                   VALUES ('legacy-run',:id,'queued','1970-01-01','{}','{}')"""
            ),
            {"id": identifier},
        )

    command.upgrade(config, "head")
    with Session(engine) as database:
        assert read_dataset(database, database.get_one(DatasetRecord, identifier)) == expected
        legacy = chart(database, database.get_one(DatasetRecord, identifier), 0, 1, False)
        assert database.scalar(text("SELECT dataset_id FROM research_runs")) == identifier
        assert database.execute(text("PRAGMA foreign_key_check")).all() == []

    sessions = sessionmaker(engine)
    assert backfill(sessions) == 1
    assert backfill(sessions) == 0
    with sessions() as database:
        record = database.get_one(DatasetRecord, identifier)
        snapshot = database.get_one(SnapshotRecord, identifier)
        assert record.payload is None
        assert snapshot.skipped_open_candles == 1
        assert snapshot.availability_policy == "assumed_at_bar_close"
        assert read_dataset(database, record) == expected
        folder = tmp_path / "research.sqlite3.market" / identifier
        assert gzip.decompress((folder / "source.gz").read_bytes()) == DATA
        parquet = folder / "v1" / "candles.parquet"
        assert chart(database, record, 0, 1, False) == legacy
        parquet.write_bytes(parquet.read_bytes() + b"corrupt")
        with pytest.raises(ValueError, match="checksum mismatch"):
            chart(database, record, 0, 1, False)
        with pytest.raises(ValueError, match="checksum mismatch"):
            read_dataset(database, record)
    engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_registration_publishes_one_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, url = migrate(tmp_path, monkeypatch)
    command.upgrade(config, "head")
    engine = create_engine(url)

    def register() -> tuple[str, bool]:
        with Session(engine) as database:
            result, created = _register(DATA, INSTRUMENT, SOURCE, database)
            return result.id, created

    results = await asyncio.gather(*(asyncio.to_thread(register) for _ in range(4)))
    identifier = results[0][0]
    assert {result[0] for result in results} == {identifier}
    assert sum(created for _, created in results) == 1
    with Session(engine) as database:
        assert read_dataset(database, database.get_one(DatasetRecord, identifier)) == load_hourly(
            DATA, INSTRUMENT, SOURCE
        )
    assert len(list((tmp_path / "research.sqlite3.market").rglob("*.*"))) == 2
    engine.dispose()


def test_trading_rules_keep_distinct_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, url = migrate(tmp_path, monkeypatch)
    command.upgrade(config, "head")
    engine = create_engine(url)
    first = datetime(2026, 1, 1, tzinfo=UTC)
    second = datetime(2026, 6, 1, tzinfo=UTC)
    rule = {
        "altname": "XBTEUR",
        "lot_decimals": 8,
        "lot_multiplier": 1,
        "tick_size": "0.01",
        "ordermin": "0.001",
        "costmin": "2",
    }

    def data(values: dict[str, object]) -> bytes:
        return json.dumps({"error": [], "result": {"XXBTZEUR": values}}).encode()

    with Session(engine) as database, database.begin():
        record_trading_rules(database, INSTRUMENT, first, data(rule))
        record_trading_rules(database, INSTRUMENT, first, data(rule))
        record_trading_rules(database, INSTRUMENT, second, data({**rule, "tick_size": "0.05"}))
        with pytest.raises(ValueError, match="different AssetPairs"):
            record_trading_rules(database, INSTRUMENT, first, data({**rule, "tick_size": "0.05"}))
        with pytest.raises(ValueError, match="finite and positive"):
            record_trading_rules(database, INSTRUMENT, second, data({**rule, "ordermin": "NaN"}))
        rows = database.scalars(
            select(TradingRulesRecord).order_by(TradingRulesRecord.observed_at)
        ).all()
        assert [row.tick_size for row in rows] == ["0.01", "0.05"]
        assert {row.lot_decimals for row in rows} == {8}
    engine.dispose()


def test_snapshot_reads_across_parquet_row_groups(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, url = migrate(tmp_path, monkeypatch)
    command.upgrade(config, "head")
    engine = create_engine(url)
    raw = "".join(f"{hour * 3600},1.000,2,1,2,1,1\n" for hour in range(18000)).encode()
    with Session(engine) as database, open_market_reader() as market:
        dataset, _ = _register(raw, INSTRUMENT, "kraken-ohlcvt", database)
        stored = read_dataset(database, database.get_one(DatasetRecord, dataset.id), market)
        assert len(stored.candles) == 18000
        assert stored.candles[-1].opened_at.timestamp() == 17999 * 3600
        path = tmp_path / "research.sqlite3.market" / dataset.id / "v1" / "candles.parquet"
        assert market.execute(
            "SELECT count(*) FROM read_parquet(?) WHERE available_at <> closed_at", [str(path)]
        ).fetchone() == (0,)
    engine.dispose()


def test_upgrade_indexes_existing_reports_without_rewriting_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, url = migrate(tmp_path, monkeypatch)
    command.upgrade(config, "20261218_05")
    engine = create_engine(url)
    manifest = {"instrument": INSTRUMENT}
    result = {
        "net_return": "0.0200",
        "net_pnl": "2",
        "max_drawdown": "0",
        "total_cost": "1",
        "fills": [{}, {}],
    }
    raw = json.dumps(
        {
            "manifest": manifest,
            "result": result,
            "first_opened_at": "first",
            "last_closed_at": "last",
            "candle_count": 3,
        }
    )
    with Session(engine) as db:
        data, _ = _register(DATA, INSTRUMENT, SOURCE, db)
        db.execute(
            text("""INSERT INTO research_runs
            (id,dataset_id,status,created_at,parameters,manifest,report)
            VALUES ('old',:id,'completed','2026-01-01','{}',:manifest,:raw)"""),
            {"id": data.id, "manifest": json.dumps(manifest), "raw": raw},
        )
        db.commit()
    command.upgrade(config, "head")
    with engine.connect() as conn:
        payload = json.loads(
            conn.scalar(text("SELECT payload FROM research_run_summaries WHERE run_id='old'"))
        )
        assert payload["manifest"] == manifest
        assert payload["net_return"] == "0.0200"
        assert payload["fill_count"] == 2
        assert conn.scalar(text("SELECT report FROM research_runs WHERE id='old'")) == raw
    engine.dispose()


def test_chart_reads_across_row_groups_without_rebuilding_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, url = migrate(tmp_path, monkeypatch)
    command.upgrade(config, "head")
    engine = create_engine(url)
    raw = "".join(
        f"{i * 3600},{100 + i % 7}.0000,110.00000000000001,95,{99 + i % 3},10,4\n"
        for i in range(17000)
    ).encode()
    with Session(engine) as db:
        data, _ = _register(raw, INSTRUMENT, "kraken-ohlcvt", db)
        record = db.get_one(DatasetRecord, data.id)
        bars = read_dataset(db, record).candles
        with patch("app.modules.datasets.storage._read_candles", side_effect=AssertionError):
            for start, stop in ((0, 1), (16383, 16386), (15555, 17000), (0, 17000)):
                result = chart(db, record, start, stop, False)
                width = (stop - start + 359) // 360
                expected = []
                for i in range(start, stop, width):
                    group = bars[i : min(stop, i + width)]
                    expected.append(
                        (
                            str(group[0].opening),
                            str(max(b.high for b in group)),
                            str(min(b.low for b in group)),
                            str(group[-1].closing),
                        )
                    )
                assert result["items"] == expected
            record.candle_count += 1
            with pytest.raises(ValueError, match="manifest"):
                chart(db, record, 1, 2, False)
    engine.dispose()


def test_visible_splits_adjust_only_earlier_prices() -> None:
    prices = ((Decimal(100), Decimal(101), Decimal(99), Decimal(100)),) * 6
    ratios = {2: Decimal("0.5"), 4: Decimal("0.25")}
    assert [row[0] for row in _adjusted(prices, 1, 6, ratios)] == [12.5, 25, 25, 100, 100]
    assert [row[0] for row in _adjusted(prices, 2, 5, ratios)] == [25, 25, 100]
