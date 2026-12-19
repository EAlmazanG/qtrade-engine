import io
import json
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path
from zipfile import ZipFile

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from qtrade_adapters.equities import Observation, Session, parse_minute_bar
from qtrade_research.alpaca_evidence import Snapshot
from qtrade_research.market_credentials import MarketCredentials

from app import capture
from app.main import app as research_app

KEY = "fixture-local-key"
SECRET = "fixture-private-value"
DAY = date(2026, 11, 27)
OPEN = datetime(2026, 11, 27, 14, 30, tzinfo=UTC)
CLOSE = datetime(2026, 11, 27, 18, 0, tzinfo=UTC)


@pytest_asyncio.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setattr(capture, "root", tmp_path)
    monkeypatch.setattr(capture, "alpaca_credentials", None)
    monkeypatch.setattr(capture, "massive_key", None)
    async with AsyncClient(
        transport=ASGITransport(app=capture.app), base_url="http://testserver"
    ) as api:
        yield api


@pytest.mark.asyncio
async def test_save_download_clear_and_isolation(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fixture(
        day: date,
        symbols: tuple[str, ...],
        feed: str,
        provider: str,
        credentials: MarketCredentials,
    ) -> Snapshot:
        assert (day, symbols, feed, provider) == (DAY, ("AAPL",), "iex", "alpaca")
        assert credentials.alpaca_headers()["APCA-API-SECRET-KEY"] == SECRET
        row = {"t": OPEN.isoformat(), "o": 100, "h": 101, "l": 99, "c": 100, "v": 20}
        return Snapshot(
            Session(DAY, OPEN, CLOSE),
            "iex",
            "history",
            symbols,
            (Observation("AAPL", parse_minute_bar(row), None),),
            CLOSE,
            CLOSE,
        )

    monkeypatch.setattr(capture, "collect_history", fixture)

    assert (await client.get("/connections")).json() == {"alpaca": False, "massive": False}
    request = {"day": DAY.isoformat(), "symbols": ["AAPL"]}
    assert (await client.post("/history", json=request)).status_code == 409
    save = await client.put(
        "/connections/alpaca", json={"alpaca_key": KEY, "alpaca_secret": SECRET}
    )
    assert save.status_code == 204 and not save.content
    assert save.headers["cache-control"] == "no-store"
    assert (await client.get("/connections")).json() == {"alpaca": True, "massive": False}

    result = await client.post("/history", json=request)
    assert result.status_code == 201
    assert result.json()["observations"] == 1
    archive = await client.get("/history/" + result.json()["bundle"])
    with ZipFile(io.BytesIO(archive.content)) as bundle:
        assert sorted(bundle.namelist()) == ["bars.parquet", "manifest.json"]
        assert json.loads(bundle.read("manifest.json"))["symbols"] == ["AAPL"]
    stored = capture.root / result.json()["bundle"]
    assert sorted(path.name for path in stored.iterdir()) == ["evidence.zip"]
    assert SECRET.encode() not in archive.content
    assert KEY.encode() not in result.content

    def fail_archive(*_args: object) -> None:
        raise OSError("fixture disk error")

    monkeypatch.setattr(capture, "ZipFile", fail_archive)
    failed = await client.post("/history", json=request)
    assert failed.status_code == 422
    assert sorted(capture.root.iterdir()) == [stored]

    assert (await client.delete("/connections/alpaca")).status_code == 204
    assert (await client.post("/history", json=request)).status_code == 409
    async with AsyncClient(
        transport=ASGITransport(app=research_app), base_url="http://testserver"
    ) as research:
        assert (await research.get("/connections")).status_code == 404


@pytest.mark.asyncio
async def test_bad_input_and_untrusted_hosts_never_echo_secrets(client: AsyncClient) -> None:
    payload = {"alpaca_key": KEY, "unexpected": SECRET}
    rejected = await client.put("/connections/alpaca", json=payload)
    assert rejected.status_code == 422
    assert SECRET not in rejected.text
    rejected = await client.put("/connections/other", json=payload)
    assert rejected.status_code == 422 and SECRET not in rejected.text
    rejected = await client.put(
        "/connections/alpaca", json=payload, headers={"Host": "app.example"}
    )
    assert rejected.status_code == 400
    assert (
        await client.put("/connections/massive", json={"massive_key": "x" * 4100})
    ).status_code == 413
    assert (await client.get("/connections")).json() == {"alpaca": False, "massive": False}


@pytest.mark.asyncio
async def test_download_research_history_uses_connections(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, bool]] = []

    def fixture(
        data: capture.ResearchHistoryRequest, credentials: MarketCredentials | None, key: str | None
    ) -> tuple[bytes, str]:
        seen.append((data.source, credentials is not None))
        if data.source == "massive-sip":
            assert credentials is not None
            assert credentials.alpaca_secret == SECRET
            assert key == KEY
            assert (data.start, data.end) == (DAY, DAY)
            return b"fixture series", "application/zip"
        assert credentials is None and key is None
        return b'{"fixture":true}', "application/json"

    monkeypatch.setattr(capture, "research_history", fixture)
    request = {
        "source": "massive-sip",
        "symbol": "SPY",
        "start": DAY.isoformat(),
        "end": DAY.isoformat(),
    }
    assert (await client.post("/research-history", json=request)).status_code == 409
    public = await client.post("/research-history", json={"source": "kraken", "symbol": "BTC/EUR"})
    assert public.status_code == 200 and public.json() == {"fixture": True}
    await client.put("/connections/alpaca", json={"alpaca_key": KEY, "alpaca_secret": SECRET})
    assert (await client.post("/research-history", json=request)).status_code == 409
    await client.put("/connections/massive", json={"massive_key": KEY})
    received = await client.post("/research-history", json=request)
    assert received.status_code == 200
    assert received.headers["content-type"] == "application/zip"
    assert received.content == b"fixture series"
    assert seen == [("kraken", False), ("massive-sip", True)]
