import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import get_session
from app.main import create_app

COLLECTION = "/api/v1/datasets"
PARAMS = {"instrument": "BTC/EUR", "source_format": "kraken-ohlcvt"}
OCTET_STREAM = {"Content-Type": "application/octet-stream"}
DATA = (Path(__file__).resolve().parents[3] / "tests/fixtures/hourly-backtest.csv").read_bytes()


@pytest_asyncio.fixture
async def client(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    engine = create_engine(f"sqlite:///{tmp_path / 'datasets.sqlite3'}")
    Base.metadata.create_all(engine)

    def session() -> Iterator[Session]:
        with Session(engine) as database:
            yield database

    app = create_app()
    app.dependency_overrides[get_session] = session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client
    engine.dispose()


@pytest.mark.asyncio
async def test_register_retry_and_read(client: AsyncClient) -> None:
    created = await client.post(COLLECTION, params=PARAMS, content=DATA, headers=OCTET_STREAM)
    repeated = await client.post(COLLECTION, params=PARAMS, content=DATA, headers=OCTET_STREAM)
    retrieved = await client.get(created.headers["Location"])

    assert (created.status_code, repeated.status_code, retrieved.status_code) == (201, 200, 200)
    assert created.json() == repeated.json() == retrieved.json()
    assert retrieved.json()["candle_count"] == 3
    assert retrieved.json()["instrument"] == "BTC/EUR"
    assert retrieved.json()["fee_market"] == "spot-EUR"
    assert "payload" not in retrieved.json()

    listed = await client.get(COLLECTION)
    assert listed.json() == {"items": [retrieved.json()], "next_cursor": None}


@pytest.mark.asyncio
async def test_listing_pages_by_dataset_id(client: AsyncClient) -> None:
    for instrument in ("BTC/EUR", "ETH/EUR"):
        response = await client.post(
            COLLECTION,
            params={**PARAMS, "instrument": instrument},
            content=DATA,
            headers=OCTET_STREAM,
        )
        assert response.status_code == 201

    first = await client.get(COLLECTION, params={"limit": 1})
    second = await client.get(COLLECTION, params={"limit": 1, "after": first.json()["next_cursor"]})
    assert first.json()["items"][0]["id"] < second.json()["items"][0]["id"]
    assert second.json()["next_cursor"] is None


@pytest.mark.asyncio
async def test_invalid_upload_is_rejected_without_a_record(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    invalid = await client.post(COLLECTION, params=PARAMS, content=b"bad", headers=OCTET_STREAM)
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "invalid_dataset"

    unsupported = await client.post(COLLECTION, params=PARAMS, content=DATA)
    assert unsupported.status_code == 415

    monkeypatch.setattr("app.modules.datasets.router.MAX_DATASET_BYTES", 1)
    oversized = await client.post(COLLECTION, params=PARAMS, content=DATA, headers=OCTET_STREAM)
    assert oversized.status_code == 413
    assert oversized.json()["detail"]["code"] == "dataset_too_large"

    assert (await client.get(COLLECTION)).json()["items"] == []
    missing = await client.get(f"{COLLECTION}/{'a' * 64}")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_edit_and_restore_hourly_history(client: AsyncClient) -> None:
    saved = await client.post(COLLECTION, params=PARAMS, content=DATA, headers=OCTET_STREAM)
    original = saved.json()
    path = saved.headers["Location"]
    body = {
        "source_id": original["id"],
        "start": original["first_opened_at"],
        "stop": "2026-01-01T11:00:00Z",
    }
    cut = await client.post(path + "/resize", json=body)
    assert cut.json()["candle_count"] == 2
    assert (await client.get(path)).json() == original
    body["stop"] = original["last_closed_at"]
    resized = await client.post(COLLECTION + "/" + cut.json()["id"] + "/resize", json=body)
    assert resized.json() == original
    body["stop"] = "2026-01-03T00:00:00Z"
    assert (await client.post(path + "/resize", json=body)).status_code == 422
    for _ in range(2):
        assert (await client.post(path + "/visibility", json={"archived": True})).is_success
    assert (await client.get(COLLECTION)).json()["items"] == [cut.json()]
    assert (await client.get(COLLECTION + "?archived=true")).json()["items"] == [original]
    assert (await client.post(path + "/visibility", json={"archived": False})).is_success
    assert (await client.get(COLLECTION + "?archived=true")).json()["items"] == []


@pytest.mark.asyncio
async def test_extend_from_rest_only_uses_closed_consistent_hours(client: AsyncClient) -> None:
    base = await client.post(COLLECTION, params=PARAMS, content=DATA, headers=OCTET_STREAM)
    path = base.headers["Location"] + "/resize"
    for close, count, status in (("105", 3, 200), ("101", 3, 422), ("105", 4, 422)):
        bars = [
            [1767265200, "98", "106", "97", close, "100", "30", count],
            [1767268800, "105", "106", "97", "99", "100", "20", 4],
            [1767272400, "99", "101", "90", "97", "100", "15", 2],
        ]
        rest = await client.post(
            COLLECTION,
            params={**PARAMS, "source_format": "kraken-ohlc-rest"},
            headers=OCTET_STREAM,
            content=json.dumps(
                {"error": [], "result": {"last": 1767268800, "XBTEUR": bars}}
            ).encode(),
        )
        body = {
            "source_id": rest.json()["id"],
            "start": base.json()["first_opened_at"],
            "stop": "2026-01-01T13:00:00Z",
        }
        response = await client.post(path, json=body)
        assert response.status_code == status
        if status == 200:
            assert response.json()["candle_count"] == 4
            body["stop"] = "2026-01-01T14:00:00Z"
            assert (await client.post(path, json=body)).status_code == 422


def test_relationship_uses_only_closed_fresh_context_once() -> None:
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from qtrade_engine.backtest import Candle
    from qtrade_research.pattern_lab import Sample

    from app.modules.market_relationship import aligned_pairs

    def bar(hour: int, duration: int = 1, reset: bool = False) -> Sample:
        start = datetime(2020, 1, 1, hour, tzinfo=UTC)
        candle = Candle(start, start + timedelta(hours=duration), *map(Decimal, [2, 3, 1, 2, 4]))
        return Sample(candle, reset=reset)

    target = [bar(1), bar(2), bar(3), bar(5), bar(6, reset=True)]
    context = [bar(0, 2), bar(3), bar(5)]
    assert list(aligned_pairs(target, context, timedelta(0))) == [(context[0], target[1])]
    assert list(aligned_pairs(target, context, timedelta(hours=1))) == [
        (context[0], target[1]),
        (context[1], target[3]),
    ]
    assert not list(aligned_pairs(target, [bar(0, 2, reset=True)], timedelta(hours=1)))
    with pytest.raises(ValueError):
        list(aligned_pairs(target, context, timedelta(minutes=-1)))


def test_catalog_resolves_versions_by_timeframe_and_excludes_archived(tmp_path: Path) -> None:
    from io import BytesIO
    from zipfile import ZipFile

    from app.modules.datasets.model import DatasetRecord
    from app.modules.datasets.series_catalog import describe, resolve
    from app.modules.pattern_archive import register

    def archive(count: int) -> bytes:
        raw = BytesIO()
        with ZipFile(raw, "w") as archive:
            archive.writestr(
                "metadata.json",
                json.dumps(
                    {
                        "format": "pattern-daily",
                        "symbol": "TEST",
                        "kind": "ETF",
                        "source": "fixture",
                        "sha256": "a" * 64,
                    }
                ),
            )
            archive.writestr(
                "bars.csv",
                "".join(
                    f"{i * 86400},{i * 86400 + 3600},10,12,8,11,30,0\n" for i in range(4, 4 + count)
                ),
            )
        return raw.getvalue()

    engine = create_engine(f"sqlite:///{tmp_path / 'catalog.sqlite3'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        with pytest.raises(ValueError, match="require a calendar"):
            register(db, archive(2))
        short = register(db, archive(2), allow_legacy_calendar=True)
        long = register(db, archive(3), allow_legacy_calendar=True)
        selected = resolve(db, "us:TEST@1d")
        assert selected.id == long
        view = describe(db, [selected])[0]
        assert view.asset_type == "etf" and view.research_only
        assert resolve(db, short).id == short
        with pytest.raises(ValueError):
            resolve(db, "us:TEST@1m")
        db.get_one(DatasetRecord, long).archived = True
        db.flush()
        assert resolve(db, "us:TEST@1d").id == short
        with pytest.raises(ValueError):
            resolve(db, long)
    engine.dispose()


@pytest.mark.parametrize(
    ("fmt", "symbol", "reference", "start", "step"),
    [
        ("pattern-minute", "TEST", "us:TEST@1m", 4 * 86400 + 52200, 60),
        ("pattern-spot-daily", "BTC/EUR", "spot:BTC/EUR@1d", 2 * 86400, 86400),
    ],
)
def test_pattern_only_clocks(
    tmp_path: Path, fmt: str, symbol: str, reference: str, start: int, step: int
) -> None:
    from io import BytesIO
    from zipfile import ZipFile

    from app.modules.datasets.series_catalog import describe, resolve
    from app.modules.pattern_archive import register, unpack
    from app.modules.pattern_worker import load_samples

    def bundle(offset: int) -> bytes:
        raw = BytesIO()
        with ZipFile(raw, "w") as archive:
            archive.writestr(
                "metadata.json",
                json.dumps(
                    {
                        "symbol": symbol,
                        "format": fmt,
                        "source": "fixture",
                        "sha256": "a" * 64,
                        "kind": "ETF" if step == 60 else "SPOT",
                    }
                ),
            )
            archive.writestr(
                "bars.csv",
                "".join(
                    f"{t},{t + step},10,12,8,11,30,0\n"
                    for t in (start + offset + i * step for i in [0, 1, 3])
                ),
            )
        return raw.getvalue()

    with pytest.raises(ValueError):
        unpack(bundle(1))
    engine = create_engine(f"sqlite:///{tmp_path / 'clock.sqlite3'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        register(db, bundle(0), allow_legacy_calendar=True)
        row = resolve(db, reference)
        view = describe(db, [row])[0]
        assert view.research_only and view.asset_type == ("etf" if step == 60 else "crypto")
        assert view.fee_market == ("us" if step == 60 else "spot-EUR")
        with pytest.raises(ValueError):
            _ = row.replay_format
        samples = load_samples(db, row)
        assert [x.reset for x in samples] == [False, False, True]
        assert samples[0].session_open == (step == 60)
        assert samples[1].slot == (1 if step == 60 else 0)
    engine.dispose()


@pytest.mark.parametrize(
    ("symbol", "expected"),
    [("BTC/USD", "spot-USD"), ("BTC/EUR", "spot-EUR"), ("BTC/USDT", None), ("EUR", None)],
)
def test_spot_profile_market_is_explicit(symbol: str, expected: str | None) -> None:
    from app.modules.datasets.model import DatasetRecord

    for source in ("pattern-hourly", "pattern-spot-daily"):
        dataset = DatasetRecord(instrument=symbol, source_format=source)
        assert dataset.fee_market == expected
