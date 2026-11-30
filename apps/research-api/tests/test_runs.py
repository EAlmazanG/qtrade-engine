import asyncio
import json
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_session
from app.main import create_app
from app.modules.runs.model import RunRecord
from app.modules.runs.worker import process_next, recover_interrupted

FIXTURES = Path(__file__).resolve().parents[3] / "tests/fixtures"
DATA = FIXTURES / "hourly-backtest.csv"
CONFIG = FIXTURES / "hourly-backtest-config.json"
RUNS = "/api/v1/runs"
Environment = tuple[AsyncClient, sessionmaker[Session]]


@pytest_asyncio.fixture
async def environment(tmp_path: Path) -> AsyncIterator[Environment]:
    engine = create_engine(f"sqlite:///{tmp_path / 'research.sqlite3'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)

    def session() -> Iterator[Session]:
        with sessions() as database:
            yield database

    app = create_app()
    app.dependency_overrides[get_session] = session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as api:
        yield api, sessions
    engine.dispose()


async def submission(api: AsyncClient) -> dict[str, object]:
    loaded = await api.post(
        "/api/v1/datasets",
        params={"instrument": "BTC/EUR", "source_format": "kraken-ohlcvt"},
        headers={"Content-Type": "application/octet-stream"},
        content=DATA.read_bytes(),
    )
    assert loaded.status_code == 201
    return {
        "dataset_id": loaded.json()["id"],
        "strategy": "close-threshold",
        "parameters": json.loads(CONFIG.read_bytes()),
    }


@pytest.mark.asyncio
async def test_durable_run_matches_cli_and_deduplicates_simultaneous_submission(
    environment,
) -> None:
    api, sessions = environment
    payload = await submission(api)
    responses = await asyncio.gather(*(api.post(RUNS, json=payload) for _ in range(3)))
    assert all(response.status_code == 202 for response in responses)
    ids = {response.json()["id"] for response in responses}
    assert len(ids) == 1
    run_id = ids.pop()
    location = responses[0].headers["Location"]
    assert (await api.get(location + "/report")).status_code == 409
    assert (await api.get(RUNS)).json()["items"][0]["status"] == "queued"
    assert process_next(sessions)
    assert not process_next(sessions)

    completed = await api.get(location + "/report")
    cli = subprocess.run(
        [
            sys.executable,
            "-m",
            "qtrade_research",
            "--instrument",
            "BTC/EUR",
            "--source-format",
            "kraken-ohlcvt",
            "--data",
            str(DATA),
            "--config",
            str(CONFIG),
        ],
        capture_output=True,
        check=True,
    )
    assert completed.content == cli.stdout.rstrip(b"\n")
    assert completed.json()["run_id"] == run_id
    again = await api.post(RUNS, json=payload)
    assert (again.status_code, again.json()["status"], again.json()["id"]) == (
        200,
        "completed",
        run_id,
    )


@pytest.mark.asyncio
async def test_recover_running_job_and_store_typed_failure(environment: Environment) -> None:
    api, sessions = environment
    queued = await api.post(RUNS, json=await submission(api))
    run_id = queued.json()["id"]
    with sessions.begin() as database:
        database.execute(update(RunRecord).where(RunRecord.id == run_id).values(status="running"))
    recover_interrupted(sessions)
    assert (await api.get(f"{RUNS}/{run_id}")).json()["status"] == "queued"

    with sessions.begin() as database:
        database.execute(update(RunRecord).where(RunRecord.id == run_id).values(manifest="{}"))
    assert process_next(sessions)
    failed = (await api.get(f"{RUNS}/{run_id}")).json()
    assert (failed["status"], failed["error_code"]) == ("failed", "run_identity_changed")
    assert (await api.get(f"{RUNS}/{run_id}/report")).status_code == 409


@pytest.mark.asyncio
async def test_catalog_and_parameter_validation_use_shared_contract(
    environment: Environment,
) -> None:
    api, _ = environment
    catalog = (await api.get("/api/v1/strategies")).json()["items"][0]
    assert catalog["id"] == "close-threshold"
    assert {field["path"] for field in catalog["fields"]} >= {"threshold", "costs.spread_bps"}

    payload = await submission(api)
    rejected = await api.post(RUNS, json={**payload, "parameters": {"threshold": "NaN"}})
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "invalid_parameters"
    invalid = json.loads(CONFIG.read_bytes())
    invalid["costs"]["spread_bps"] = "-1"
    rejected_field = await api.post(RUNS, json={**payload, "parameters": invalid})
    assert rejected_field.status_code == 422
    assert rejected_field.json()["detail"]["field"] == "costs.spread_bps"
    assert (await api.get(RUNS)).json()["items"] == []
