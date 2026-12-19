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
