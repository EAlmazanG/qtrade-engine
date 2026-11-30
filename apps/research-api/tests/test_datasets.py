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
