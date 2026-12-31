import asyncio
import json
import subprocess
import sys
from base64 import b64encode
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from qtrade_adapters.equities import Feed, Observation, parse_minute_bar
from qtrade_adapters.equities import Session as EquityCalendarSession
from qtrade_research.alpaca_evidence import Provider, Snapshot, write_snapshot
from qtrade_research.equity_series import pack_equity_series
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.session import get_session
from app.main import create_app
from app.modules.runs.chart import _equity_prices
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
async def test_entry_preview_at_exact_cash_boundary(environment: Environment) -> None:
    api, sessions = environment
    data = await submission(api)
    path = "/api/v1/fee-profiles/entry"
    order = {
        "dataset_id": data["dataset_id"],
        "initial_cash": "205.0401",
        "order_quantity": "2",
        "costs": json.loads(CONFIG.read_bytes())["costs"],
    }
    response = await api.post(path, json=order)
    quote = {key: Decimal(value) for key, value in response.json().items()}
    assert quote == {
        "reference_price": 101,
        "execution_price": Decimal("102.01"),
        "commission": Decimal("1.0201"),
        "required_cash": Decimal("205.0401"),
        "shortfall": 0,
    }
    short = await api.post(path, json={**order, "initial_cash": "205.04"})
    assert Decimal(short.json()["shortfall"]) == Decimal("0.0001")
    assert (await api.post(path, json={**order, "order_quantity": "0"})).status_code == 422
    assert (await api.post(path, json={**order, "dataset_id": "b" * 64})).status_code == 404
    assert not process_next(sessions)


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
    assert (await api.get(location + "/summary")).status_code == 409
    assert (await api.get(location + "/candles?start=0&stop=1")).status_code == 409
    assert (await api.get(RUNS)).json()["items"][0]["status"] == "queued"
    assert (await api.get(RUNS + "/summaries")).json()["items"] == []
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
    prices = await api.get(location + "/candles?start=1&stop=3")
    assert prices.json() == {
        "start": 1,
        "stop": 3,
        "step": 1,
        "splits": [],
        "items": [["103", "105", "98", "99"], ["98", "106", "97", "105"]],
    }
    assert (await api.get(location + "/candles?start=1&stop=4")).status_code == 422
    summary = await api.get(location + "/summary")
    assert summary.status_code == 200
    assert (await api.get(RUNS + "/summaries?limit=1")).json() == {
        "items": [summary.json()],
        "next_cursor": None,
    }
    assert (await api.get(RUNS + "/summaries?after=" + run_id)).json()["items"] == []
    full_report = completed.json()
    assert summary.json() == {
        "run_id": run_id,
        "manifest": full_report["manifest"],
        "first_opened_at": full_report["first_opened_at"],
        "last_closed_at": full_report["last_closed_at"],
        "candle_count": full_report["candle_count"],
        "net_return": full_report["result"]["net_return"],
        "max_drawdown": full_report["result"]["max_drawdown"],
        "net_pnl": full_report["result"]["net_pnl"],
        "total_cost": full_report["result"]["total_cost"],
        "fill_count": len(full_report["result"]["fills"]),
    }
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
    retried = (await api.post(f"{RUNS}/{run_id}/retry")).json()
    assert retried["status"] == "queued" and retried["error_code"] is None
    assert retried["retries"][0]["error_code"] == "run_identity_changed"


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
    invalid["costs"].update(
        commission_bps="0", spread_bps="0", commission_per_share="0.0035", maximum_fee_bps="100"
    )
    wrong_market = await api.post(RUNS, json={**payload, "parameters": invalid})
    assert wrong_market.status_code == 422
    assert wrong_market.json()["detail"]["field"] == "costs"
    assert (await api.get(RUNS)).json()["items"] == []


async def experiment_submission(api: AsyncClient) -> dict[str, object]:
    saved = await api.post(
        "/api/v1/datasets",
        params={"instrument": "BTC/EUR", "source_format": "kraken-ohlcvt"},
        headers={"Content-Type": "application/octet-stream"},
        content=(FIXTURES / "walk-forward-hourly.csv").read_bytes(),
    )
    assert saved.status_code == 201
    return {
        "dataset_id": saved.json()["id"],
        "configuration": json.loads((FIXTURES / "walk-forward.json").read_bytes()),
    }


@pytest.mark.asyncio
async def test_failed_selection_cannot_start_a_fixed_replay(environment: Environment) -> None:
    from app.modules.experiments.worker import process_experiment

    api, sessions = environment
    submission = await experiment_submission(api)
    configuration = submission["configuration"]
    assert isinstance(configuration, dict)
    configuration["rules"]["minimum_fills"] = 20
    job = await api.post("/api/v1/experiments", json=submission)
    assert process_experiment(sessions)
    response = await api.post(job.headers["Location"] + "/replay")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "candidate_unavailable"
    assert not process_next(sessions)


@pytest.mark.asyncio
@pytest.mark.parametrize("moving", [False, True])
async def test_persisted_experiment_matches_offline_cli(
    environment: Environment, tmp_path: Path, moving: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QTRADE_RESEARCH_WORKERS", "2")
    from app.modules.experiments.model import ExperimentRecord
    from app.modules.experiments.worker import process_experiment, recover_experiments

    api, sessions = environment
    submission = await experiment_submission(api)
    configuration = submission["configuration"]
    assert isinstance(configuration, dict)
    if moving:
        del configuration["thresholds"]
        del configuration["parameters"]["threshold"]
        configuration["period_grid"] = [{"fast_period": 1, "slow_period": 2}]
        configuration["windows"]["warmup_bars"] = 1
    config_path = tmp_path / "experiment.json"
    config_path.write_text(json.dumps(configuration))
    path = "/api/v1/experiments"
    first, duplicate = await asyncio.gather(
        api.post(path, json=submission), api.post(path, json=submission)
    )
    assert first.status_code == duplicate.status_code == 202
    assert first.json()["id"] == duplicate.json()["id"]
    location = first.headers["Location"]
    experiment_id = first.json()["id"]
    replay = location + "/replay"
    assert (await api.post(replay)).status_code == 409
    uncertainty = location + "/report/uncertainty"
    assert (await api.get(uncertainty)).status_code == 409
    with sessions.begin() as database:
        database.execute(
            update(ExperimentRecord)
            .where(ExperimentRecord.id == experiment_id)
            .values(status="running", completed_replays=2)
        )
    recover_experiments(sessions)
    restarted = (await api.get(location)).json()
    assert (restarted["status"], restarted["completed_replays"]) == ("queued", 0)
    assert process_experiment(sessions)
    assert not process_experiment(sessions)
    result = (await api.get(location)).json()
    assert result["status"] == "completed"
    assert 0 < result["completed_replays"] <= result["planned_replays"]
    if not moving:
        assert (result["completed_replays"], result["planned_replays"]) == (28, 28)
    report = await api.get(location + "/report")
    cli = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "qtrade_research.experiments",
            "run",
            "--data",
            str(FIXTURES / "walk-forward-hourly.csv"),
            "--config",
            str(config_path),
            "--instrument",
            "BTC/EUR",
            "--source-format",
            "kraken-ohlcvt",
        ]
    )
    assert report.content == cli.rstrip(b"\n")
    assert ("proposed_periods" in report.json()) == moving
    replayed = await api.post(replay)
    proposal = report.json().get("proposed_periods" if moving else "proposed_threshold")
    assert proposal is not None
    assert replayed.status_code == 202
    assert replayed.json()["dataset_id"] == submission["dataset_id"]
    assert process_next(sessions)
    fixed = (await api.get(replayed.headers["Location"] + "/report")).json()
    assert fixed["terminal"]["version"] == 1
    assert fixed["candle_count"] == len(
        (FIXTURES / "walk-forward-hourly.csv").read_bytes().splitlines()
    )
    settings = fixed["manifest"]["parameters"]
    assert settings["strategy"] == (proposal if moving else {"threshold": proposal})
    assert settings["costs"] == configuration["parameters"]["costs"]
    assert (await api.post(replay)).json()["id"] == replayed.json()["id"]
    report_path = tmp_path / "report.json"
    report_path.write_bytes(report.content)
    diagnostic = await api.get(uncertainty)
    assert diagnostic.status_code == 200
    assert diagnostic.json()["interval_unavailable_reason"] == "insufficient_folds"
    assert diagnostic.content == subprocess.check_output(
        [sys.executable, "-m", "qtrade_research.experiments", "diagnose", "--report", report_path],
    ).rstrip(b"\n")
    assert (await api.get(uncertainty, params={"searches": 0})).status_code == 422
    assert (await api.get(uncertainty, params={"searches": 4})).json()["family_size"] == 8
    invalid = await api.get(uncertainty, params={"scenario": "unknown"})
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "invalid_experiment_diagnostic"


@pytest.mark.asyncio
async def test_cancelling_queued_and_active_experiments_is_terminal(
    environment: Environment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.experiments.model import ExperimentRecord
    from app.modules.experiments.worker import process_experiment

    api, sessions = environment
    payload = await experiment_submission(api)
    path = "/api/v1/experiments"
    created = await api.post(path, json=payload)
    job = created.headers["Location"]
    assert (await api.post(job + "/cancel")).json()["status"] == "cancelled"
    assert (await api.post(job + "/cancel")).json()["status"] == "cancelled"
    assert not process_experiment(sessions)
    assert (await api.get(job + "/report")).status_code == 409

    payload["configuration"]["thresholds"] = ["101", "120"]
    created = await api.post(path, json=payload)
    assert created.status_code == 202
    second = created.headers["Location"]

    def cancel_after_claim(*args, checkpoint, **kwargs) -> None:
        with sessions.begin() as database:
            database.execute(
                update(ExperimentRecord)
                .where(ExperimentRecord.id == created.json()["id"])
                .values(status="cancelled")
            )
        checkpoint()
        pytest.fail("cancelled experiment continued")

    monkeypatch.setattr(
        "app.modules.experiments.worker.run_normalized_experiment", cancel_after_claim
    )
    assert process_experiment(sessions)
    assert (await api.get(second)).json()["status"] == "cancelled"
    assert (await api.get(second + "/report")).status_code == 409


def _session_zip(
    tmp_path: Path,
    day: date,
    minutes: int,
    price: int,
    final: int,
    *,
    pattern: tuple[int, ...] = (),
    provider: Provider = "alpaca",
    feed: Feed = "sip",
) -> tuple[Path, Path]:
    opening = datetime(day.year, day.month, day.day, 14, 30, tzinfo=UTC)
    close = opening + timedelta(minutes=minutes)
    observations = []
    for index in range(minutes):
        stamp = opening + timedelta(minutes=index)
        value = (
            pattern[index % len(pattern)] if pattern else (final if index == minutes - 1 else price)
        )
        row = dict(t=stamp.isoformat(), o=value, h=value, l=value, c=value, v=20)
        observations.append(Observation("AAPL", parse_minute_bar(row), None))
    folder = tmp_path / day.isoformat()
    write_snapshot(
        folder,
        Snapshot(
            EquityCalendarSession(day, opening, close),
            feed,
            "history",
            ("AAPL",),
            tuple(observations),
            close,
            close,
            provider=provider,
        ),
    )
    bundle = tmp_path / f"{day.isoformat()}.zip"
    with ZipFile(bundle, "w") as archive:
        for name in ("manifest.json", "bars.parquet"):
            archive.write(folder / name, name)
    return bundle, folder


@pytest.mark.asyncio
@pytest.mark.parametrize("series", [False, True])
async def test_equity_report_matches_cli(
    environment: Environment, tmp_path: Path, series: bool
) -> None:
    api, sessions = environment
    bundle, folder = _session_zip(tmp_path, date(2026, 11, 27), 210, 100, 90)
    source_format = "us-equity-series" if series else "us-equity-session"
    headers = {"Content-Type": "application/octet-stream"}
    params = {"instrument": "AAPL", "source_format": source_format}
    configuration = json.loads(CONFIG.read_bytes())
    if series:
        _session_zip(tmp_path, date(2026, 11, 30), 390, 50, 50)
        metadata = {
            "schema_version": 1,
            "symbol": "AAPL",
            "calendar_source": "Synthetic US regular sessions",
            "sessions": ["2026-11-27", "2026-11-30"],
            "corporate_actions": {
                "source": "Synthetic regression fixture",
                "splits": [{"effective_date": "2026-11-30", "new_shares": 2, "old_shares": 1}],
                "dividends": [
                    {
                        "event_id": "fixture",
                        "ex_date": "2026-11-30",
                        "pay_date": "2026-12-01",
                        "amount_per_share": "1",
                    }
                ],
            },
        }
        definition = json.dumps(metadata).encode()
        raw = pack_equity_series(definition, tmp_path, "AAPL")
        assert pack_equity_series(definition, tmp_path, "AAPL") == raw
        bundle = tmp_path / "series.zip"
        bundle.write_bytes(raw)

        missing = BytesIO()
        with ZipFile(missing, "w") as archive:
            archive.writestr("series.json", definition)
            archive.write(tmp_path / "2026-11-27.zip", "sessions/2026-11-27.zip")
        rejected = await api.post(
            "/api/v1/datasets", params=params, headers=headers, content=missing.getvalue()
        )
        assert rejected.status_code == 422
        assert "declared market calendar" in rejected.json()["detail"]["message"]

        configuration["costs"] = {
            "commission_bps": "0",
            "minimum_fee": "1",
            "spread_bps": "0",
            "slippage_bps": "0",
        }
    else:
        configuration["costs"].update(
            commission_bps="0", commission_per_share="0.0035", maximum_fee_bps="100"
        )
        invalid = BytesIO()
        with ZipFile(invalid, "w") as archive:
            archive.writestr("../manifest.json", "{}")
            archive.write(folder / "bars.parquet", "bars.parquet")
        assert (
            await api.post(
                "/api/v1/datasets", params=params, headers=headers, content=invalid.getvalue()
            )
        ).status_code == 422

    for status in (201, 200):
        stored = await api.post(
            "/api/v1/datasets", params=params, headers=headers, content=bundle.read_bytes()
        )
        assert stored.status_code == status
    dataset = stored.json()
    assert dataset["candle_count"] == (600 if series else 210)
    entry = {
        "dataset_id": dataset["id"],
        "initial_cash": "1000",
        "order_quantity": "2",
        "costs": configuration["costs"],
    }
    preview = "/api/v1/fee-profiles/entry"
    assert (await api.post(preview, json=entry)).status_code == 200
    assert (await api.post(preview, json={**entry, "order_quantity": "0.5"})).status_code == 422
    if not series:
        other_folder = tmp_path / "other-feed"
        other_folder.mkdir()
        other, _ = _session_zip(other_folder, date(2026, 11, 27), 210, 100, 90, feed="iex")
        alternate = await api.post(
            "/api/v1/datasets", params=params, headers=headers, content=other.read_bytes()
        )
        assert alternate.status_code == 201
        resized = await api.post(
            stored.headers["Location"] + "/resize",
            json={
                "source_id": alternate.json()["id"],
                "start": "2026-11-27T00:00:00Z",
                "stop": "2026-11-28T00:00:00Z",
            },
        )
        assert resized.status_code == 422
        assert resized.json()["detail"]["code"] == "invalid_coverage"
    assert (await api.get("/api/v1/datasets?market=crypto")).json()["items"] == []

    payload = {
        "dataset_id": dataset["id"],
        "strategy": "close-threshold",
        "parameters": configuration,
    }
    invalid_run = await api.post(
        RUNS,
        json={
            **payload,
            "parameters": {**configuration, "order_quantity": "1.5"},
        },
    )
    assert invalid_run.status_code == 422
    assert invalid_run.json()["detail"]["field"] == "order_quantity"
    queued = await api.post(RUNS, json=payload)
    assert queued.status_code == 202
    assert process_next(sessions)
    report = await api.get(queued.headers["Location"] + "/report")
    config = tmp_path / "run.json"
    config.write_text(json.dumps(configuration))
    cli = subprocess.run(
        [
            sys.executable,
            "-m",
            "qtrade_research",
            "--instrument",
            "AAPL",
            "--source-format",
            source_format,
            "--data",
            str(bundle),
            "--config",
            str(config),
        ],
        capture_output=True,
        check=True,
    )
    assert report.content == cli.stdout.rstrip(b"\n")
    output = report.json()
    assert output["manifest"]["currency"] == "USD"
    assert output["manifest"]["cost_model_version"] == (1 if series else 2)
    assert output["result"]["fills"][0]["filled_at"] == "2026-11-27T14:31:00+00:00"
    if series:
        version = payload["dataset_id"]
        interval = {
            "source_id": version,
            "start": "2026-11-30T00:00:00Z",
            "stop": "2026-12-01T00:00:00Z",
        }
        cut = await api.post(f"/api/v1/datasets/{version}/resize", json=interval)
        assert cut.json()["candle_count"] == 390
        assert (
            await api.post(f"/api/v1/datasets/{version}/visibility", json={"archived": True})
        ).is_success
        path = queued.headers["Location"] + "/candles?start=1&stop=600"
        original = (await api.get(path)).json()
        hits = _equity_prices.cache_info().hits
        adjusted = (await api.get(path + "&adjusted=true")).json()
        assert _equity_prices.cache_info().hits == hits + 1
        assert original["step"] == 2
        assert original["splits"] == [210]
        assert adjusted["adjustments"] == [{"index": 210, "factor": "0.5"}]
        assert list(map(Decimal, original["items"][104])) == [90, 90, 50, 50]
        assert list(map(Decimal, adjusted["items"][104])) == [45, 50, 45, 50]
        assert adjusted["items"][105:] == original["items"][105:]
        sale = output["result"]["fills"][1]
        assert sale["filled_at"] == "2026-11-30T14:30:00+00:00"
        assert sale["quantity"] == "4"
        assert output["result"]["cash"] == "998"
        assert output["result"]["net_pnl"] == "2"


@pytest.mark.asyncio
async def test_moving_average_catalog_and_cli_match(
    environment: Environment, tmp_path: Path
) -> None:
    api, sessions = environment
    payload = await submission(api)
    catalog = (await api.get("/api/v1/strategies")).json()["items"]
    strategy = next(entry for entry in catalog if entry["id"] == "moving-average")
    fields = {field["path"]: field["default"] for field in strategy["fields"]}
    assert (fields["fast_period"], fields["slow_period"]) == ("10", "30")

    parameters = json.loads(CONFIG.read_bytes())
    del parameters["threshold"]
    parameters.update(fast_period="1", slow_period="2")
    payload.update(strategy="moving-average", parameters=parameters)
    invalid = await api.post(
        RUNS,
        json={
            **payload,
            "parameters": {**parameters, "fast_period": "2"},
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["field"] == "slow_period"

    queued = await api.post(RUNS, json=payload)
    assert queued.status_code == 202
    assert process_next(sessions)
    report = await api.get(queued.headers["Location"] + "/report")
    config = tmp_path / "moving-average.json"
    config.write_text(json.dumps(parameters))
    cli = subprocess.run(
        [
            sys.executable,
            "-m",
            "qtrade_research",
            "--instrument",
            "BTC/EUR",
            "--source-format",
            "kraken-ohlcvt",
            "--strategy",
            "moving-average",
            "--data",
            str(DATA),
            "--config",
            str(config),
        ],
        capture_output=True,
        check=True,
    )
    assert report.content == cli.stdout.rstrip(b"\n")
    output = report.json()
    assert output["manifest"]["strategy"] == "moving-average"
    assert output["manifest"]["parameters"]["strategy"] == {"fast_period": 1, "slow_period": 2}
    assert output["result"]["pending_signal"]["side"] == "buy"


@pytest.mark.asyncio
@pytest.mark.parametrize("series", [False, True])
async def test_equity_experiment_and_frozen_sample(
    environment: Environment, tmp_path: Path, series: bool
) -> None:
    from qtrade_research.holdout import evaluate_final, freeze_candidate

    from app.modules.experiments.worker import process_experiment

    api, sessions = environment
    pattern = (108, 106, 91, 99, 121, 116, 84, 124, 93, 119)
    source_format = "us-equity-series" if series else "us-equity-session"

    def evidence(
        day: date, minutes: int, provider: Provider = "alpaca", feed: Feed = "sip"
    ) -> bytes:
        folder = tmp_path / f"{day}-{provider}-{feed}"
        folder.mkdir()
        bundle, _ = _session_zip(
            folder, day, minutes, 0, 0, pattern=pattern, provider=provider, feed=feed
        )
        if not series:
            return bundle.read_bytes()
        return pack_equity_series(
            json.dumps(
                {
                    "schema_version": 1,
                    "symbol": "AAPL",
                    "calendar_source": "Synthetic US regular sessions",
                    "sessions": [day.isoformat()],
                    "corporate_actions": {"source": "Fixture", "splits": [], "dividends": []},
                }
            ).encode(),
            folder,
            "AAPL",
        )

    development = evidence(date(2026, 11, 27), 210)
    final = evidence(date(2026, 11, 30), 390)
    stored = await api.post(
        "/api/v1/datasets",
        params={"instrument": "AAPL", "source_format": source_format},
        headers={"Content-Type": "application/octet-stream"},
        content=development,
    )
    assert stored.status_code == 201
    configuration = json.loads((FIXTURES / "walk-forward.json").read_bytes())
    del configuration["parameters"]["threshold"]
    del configuration["thresholds"]
    configuration["period_grid"] = [
        {"fast_period": 1, "slow_period": 2},
        {"fast_period": 1, "slow_period": 3},
    ]
    configuration["windows"] = {
        "training_bars": 20,
        "test_bars": 10,
        "gap_bars": 1,
        "warmup_bars": 2,
    }
    configuration["budget"]["max_replays"] = 200
    if series:
        configuration["parameters"]["costs"].update(
            commission_bps="0",
            commission_per_share="0.0035",
            maximum_fee_bps="100",
            sell_assessment_bps="0.206",
            sell_assessment_per_share="0.000195",
            maximum_sell_share_assessment="9.79",
        )
    invalid_params = {**configuration["parameters"], "order_quantity": "1.5"}
    invalid = await api.post(
        "/api/v1/experiments",
        json={
            "dataset_id": stored.json()["id"],
            "configuration": {**configuration, "parameters": invalid_params},
        },
    )
    assert invalid.status_code == 422
    queued = await api.post(
        "/api/v1/experiments",
        json={
            "dataset_id": stored.json()["id"],
            "configuration": configuration,
        },
    )
    assert queued.status_code == 202
    assert process_experiment(sessions)
    report = await api.get(queued.headers["Location"] + "/report")
    assert report.status_code == 200
    config_path = tmp_path / "equity-experiment.json"
    config_path.write_text(json.dumps(configuration))
    data_path = tmp_path / "development.zip"
    data_path.write_bytes(development)
    cli = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "qtrade_research.experiments",
            "run",
            "--data",
            str(data_path),
            "--config",
            str(config_path),
            "--instrument",
            "AAPL",
            "--source-format",
            source_format,
        ]
    )
    assert report.content == cli.rstrip(b"\n")
    output = report.json()
    assert output["identity"]["protocol"] == "equity-minute-moving-average-walk-forward-v1"
    assert output["identity"]["cost_model_version"] == (3 if series else 1)
    assert output["folds"][0]["trials"][0]["metrics"]["sharpe_hourly"] is None
    report_path = tmp_path / "report.json"
    report_path.write_bytes(report.content)
    fixed = json.loads(
        subprocess.check_output(
            [
                sys.executable,
                "-m",
                "qtrade_research.experiments",
                "sensitivity",
                "--report",
                str(report_path),
                "--data",
                str(data_path),
                "--config",
                str(config_path),
                "--instrument",
                "AAPL",
                "--source-format",
                source_format,
                "--window-notional",
                "500",
            ]
        )
    )
    assert fixed["experiment_id"] == output["experiment_id"]
    assert len(fixed["parameters"]) == 2
    assert fixed["quote_currency"] == "USD"
    assert fixed["quantity_increment"] == "1"
    assert all(fold["order_quantity"].isdigit() for fold in fixed["folds"])
    assert fixed["folds"][0]["opened_at"] == output["folds"][0]["validation_opened_at"]
    assert fixed["folds"][0]["trials"][0]["metrics"]["sharpe_hourly"] is None
    with pytest.raises(ValueError, match="original equity research archive"):
        freeze_candidate(output)
    with pytest.raises(ValueError, match="original equity research archive"):
        freeze_candidate(output, research_data=final)
    frozen = freeze_candidate(output, research_data=development)
    frozen_cli = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "qtrade_research.experiments",
            "freeze",
            "--report",
            str(report_path),
            "--research-data",
            str(data_path),
        ]
    )
    assert json.loads(frozen_cli) == frozen
    with pytest.raises(ValueError, match="after the research cutoff"):
        evaluate_final(development, source_format, frozen)
    for different in (
        evidence(date(2026, 11, 30), 390, provider="massive"),
        evidence(date(2026, 11, 30), 390, feed="iex"),
    ):
        with pytest.raises(ValueError, match="frozen provider and feed"):
            evaluate_final(different, source_format, frozen)
    evaluated = evaluate_final(final, source_format, frozen)
    assert evaluated["first_opened_at"].isoformat() == "2026-11-30T14:30:00+00:00"
    assert evaluated["scored_first_opened_at"].isoformat() == "2026-11-30T14:32:00+00:00"
    assert evaluated["scored_candle_count"] == 388


@pytest.mark.asyncio
async def test_daily_equity_report_matches_cli(environment: Environment, tmp_path: Path) -> None:
    from qtrade_research.equity_daily import pack_equity_daily

    api, sessions = environment
    days = ["2026-11-27", "2026-11-30"]
    manifest = json.dumps(
        {
            "series": {
                "schema_version": 1,
                "symbol": "SPY",
                "calendar_source": "Synthetic test calendar",
                "sessions": days,
                "corporate_actions": {"source": "Fixture", "splits": [], "dividends": []},
            },
            "market_hours": {
                days[0]: [f"{days[0]}T09:30:00-05:00", f"{days[0]}T13:00:00-05:00"],
                days[1]: [f"{days[1]}T09:30:00-05:00", f"{days[1]}T16:00:00-05:00"],
            },
        }
    ).encode()
    source = BytesIO()
    with ZipFile(source, "w") as archive:
        archive.writestr(
            "spy.csv",
            "20261127 00:00,950000,1000000,900000,900000,1000\n"
            "20261130 00:00,960000,990000,940000,980000,1000\n",
        )
    bundle = pack_equity_daily(source.getvalue(), manifest, "SPY")
    assert bundle == pack_equity_daily(source.getvalue(), manifest, "SPY")
    with pytest.raises(ValueError, match="Unexpected trade date"):
        pack_equity_daily(source.getvalue(), manifest.replace(b"2026-11-30", b"2026-12-01"), "SPY")

    registered = await api.post(
        "/api/v1/datasets",
        params={"instrument": "SPY", "source_format": "us-equity-daily"},
        headers={"Content-Type": "application/octet-stream"},
        content=bundle,
    )
    assert registered.status_code == 201
    assert registered.json()["candle_count"] == 2
    version = registered.json()["id"]
    interval = {
        "source_id": version,
        "start": "2026-11-27T00:00:00Z",
        "stop": "2026-11-28T00:00:00Z",
    }
    cut = await api.post(f"/api/v1/datasets/{version}/resize", json=interval)
    assert cut.json()["candle_count"] == 1
    interval["stop"] = "2026-12-01T00:00:00Z"
    expanded = await api.post("/api/v1/datasets/" + cut.json()["id"] + "/resize", json=interval)
    assert expanded.json() == registered.json()
    unwrapped = await api.post(
        "/api/v1/datasets/import-daily?instrument=SPY",
        json={
            "archive_base64": b64encode(source.getvalue()).decode(),
            "manifest": manifest.decode(),
        },
    )
    assert unwrapped.status_code == 200
    assert unwrapped.json() == registered.json()
    updated = json.loads(manifest)
    updated["series"]["sessions"] = [days[1]]
    updated["market_hours"] = {
        "2026-11-30": ["2026-11-30T09:30:00-05:00", "2026-11-30T16:00:00-05:00"]
    }
    newer = await api.post(
        "/api/v1/datasets/import-daily?instrument=SPY",
        json={
            "archive_base64": b64encode(source.getvalue()).decode(),
            "manifest": json.dumps(updated),
        },
    )
    assert newer.status_code == 201
    result = await api.get("/api/v1/datasets", params={"symbol": "sp", "limit": 1})
    assert result.status_code == 200
    assert result.json()["items"][0]["instrument"] == "SPY"
    next_page = await api.get(
        "/api/v1/datasets",
        params={"symbol": "sp", "limit": 1, "after": result.json()["next_cursor"]},
    )
    assert {result.json()["items"][0]["id"], next_page.json()["items"][0]["id"]} == {
        registered.json()["id"],
        newer.json()["id"],
    }
    assert (await api.get("/api/v1/datasets?market=crypto")).json()["items"] == []
    configuration = json.loads(CONFIG.read_bytes())
    configuration.update(threshold="85", initial_cash="1000", order_quantity="1")
    queued = await api.post(
        RUNS,
        json={
            "dataset_id": registered.json()["id"],
            "strategy": "close-threshold",
            "parameters": configuration,
        },
    )
    assert queued.status_code == 202
    assert process_next(sessions)
    report = await api.get(queued.headers["Location"] + "/report")
    assert report.status_code == 200
    output = report.json()
    assert output["manifest"]["model"] == "us-equity-daily-next-open-v1"
    fill = output["result"]["fills"][0]
    assert fill["signal"]["available_at"] == "2026-11-27T18:00:00+00:00"
    assert fill["filled_at"] == "2026-11-30T14:30:00+00:00"
    assert Decimal(fill["reference_price"]) == Decimal(96)
    bundle_path = tmp_path / "daily.zip"
    config_path = tmp_path / "daily-config.json"
    bundle_path.write_bytes(bundle)
    config_path.write_text(json.dumps(configuration))
    cli = subprocess.check_output(
        [
            sys.executable,
            "-m",
            "qtrade_research",
            "--instrument",
            "SPY",
            "--data",
            str(bundle_path),
            "--config",
            str(config_path),
            "--source-format",
            "us-equity-daily",
        ]
    )
    assert report.content == cli.rstrip(b"\n")


@pytest.mark.asyncio
async def test_pattern_job_isolated_cancel_retry_and_report(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    data = await submission(api)
    path = "/api/v1/patterns"
    design = {"dataset_id": data["dataset_id"], "studies": 2}
    check = (await api.post(path + "/capacity", json=design)).json()
    assert check["family_size"] == 632
    assert check["minimum_blocks"] == 15
    assert len(check["checks"]) == 4
    assert not any(row["feasible"] for row in check["checks"])
    assert (await api.get(path)).json() == []
    payload = {**design, "cost_bps": "8"}
    assert (await api.post(path, json={**payload, "studies": 0})).status_code == 422
    created = (await api.post(path, json=payload)).json()
    url = path + "/" + created["id"]
    assert (await api.post(url + "/cancel")).json()["status"] == "cancelled"
    assert not process_pattern(sessions)
    assert (await api.post(path, json=payload)).json()["status"] == "queued"
    assert process_pattern(sessions)
    assert (await api.get(url)).json()["status"] == "completed"
    report = (await api.get(url + "/report")).json()
    assert report["family_size"] == 632
    assert len(report["results"]) == 316
    assert all(row["status"] == "insufficient" for row in report["results"])
    assert (await api.post(path, json=payload)).json()["status"] == "completed"
    assert len((await api.get(path)).json()) == 1


@pytest.mark.asyncio
async def test_pattern_report_from_equity_snapshot(
    environment: Environment, tmp_path: Path
) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    bundle, _ = _session_zip(tmp_path, date(2026, 11, 27), 210, 100, 90)
    loaded = await api.post(
        "/api/v1/datasets",
        params={"instrument": "AAPL", "source_format": "us-equity-session"},
        headers={"Content-Type": "application/octet-stream"},
        content=bundle.read_bytes(),
    )
    job = await api.post(
        "/api/v1/patterns", json={"dataset_id": loaded.json()["id"], "cost_bps": "10"}
    )
    assert process_pattern(sessions)
    report = (await api.get("/api/v1/patterns/" + job.json()["id"] + "/report")).json()
    assert report["config"]["instrument"] == "AAPL"
    assert report["config"]["bars"] == 210
    assert report["config"]["embargo_bars"] == 140
    assert all(row["pairs"] == 0 for row in report["results"])


@pytest.mark.asyncio
async def test_pattern_combination_lineage_and_replay(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/patterns"
    assert len((await api.get(path + "/catalog")).json()["events"]) == 79
    body = {"dataset_id": (await submission(api))["dataset_id"], "cost_bps": "10"}
    parent = (await api.post(path, json=body)).json()["id"]
    assert process_pattern(sessions)
    for invalid in [["doji"], ["doji", "doji"], ["doji", "unknown"]]:
        assert (await api.post(path, json={**body, "combination": invalid})).status_code == 422
    names = ["high_volume", "doji"]
    combo = {**body, "combination": names, "parent_id": parent}
    assert (await api.post(path, json=combo)).status_code == 422
    combo["studies"] = 2
    key = (await api.post(path, json=combo)).json()["id"]
    assert key == (await api.post(path, json={**combo, "combination": names[::-1]})).json()["id"]
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + key + "/report")).json()
    assert report["config"]["parent_id"] == parent
    assert report["config"]["combination"] == sorted(names)
    assert report["family_size"] == 656
    assert len(report["results"]) == 12
    assert report["candidates"] == []


@pytest.mark.asyncio
async def test_context_job_preserves_time_and_validates_frames(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/patterns"
    body = {"dataset_id": (await submission(api))["dataset_id"], "cost_bps": "8"}
    meta = (await api.get(path + "/catalog")).json()
    assert meta["horizons"] == [1, 5, 10, 20]
    assert meta["robust_defaults"]["horizons"] == [1, 5, 10, 20, 50]
    assert (
        await api.post(path + "/capacity", json={**body, "robustness": meta["robust_defaults"]})
    ).is_success
    assert "trend_up" in meta["states"]
    assert meta["frames"]["hourly"]["4h"] == 4
    invalid = await api.post(path, json={**body, "combination": ["doji", "doji@5m:3:0"]})
    assert invalid.status_code == 422
    names = ["doji", "doji@4h:3:1", "trend_up@1d:1:0"]
    item = (await api.post(path, json={**body, "combination": names})).json()
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + item["id"] + "/report")).json()
    assert report["config"]["version"] == 3
    assert report["config"]["combination"] == names
    assert report["config"]["conditions"][1] == {
        "event": "doji",
        "frame": "4h",
        "window": 3,
        "lag": 1,
    }
    assert len(report["results"]) == 28
    assert not report["candidates"]


@pytest.mark.asyncio
async def test_robustness_contract(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/patterns"
    key = (await submission(api))["dataset_id"]
    body = {"dataset_id": key, "cost_bps": "8"}
    options = {"horizons": [1, 50], "all_frames": True, "auto_pairs": True}
    for bad in [{"horizons": [0]}, {"horizons": [1, 1]}, {"stop": 0}, {"additional": [key]}]:
        assert (
            await api.post(path, json={**body, "robustness": {**options, **bad}})
        ).status_code == 422
    response = await api.post(path, json={**body, "robustness": options})
    assert response.status_code == 200
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + response.json()["id"] + "/report")).json()
    assert report["config"]["version"] == 4
    assert report["config"]["evidence_version"] == 3
    assert report["config"]["robustness"]["horizons"] == [1, 50]
    assert len(report["assets"][0]["reports"]) == 7
    assert report["assets"][0]["reports"][0]["rows"] == []


@pytest.mark.asyncio
async def test_multiple_pattern_histories(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/patterns"
    key = (await submission(api))["dataset_id"]
    second = await api.post(
        "/api/v1/datasets",
        params={"instrument": "ETH/EUR", "source_format": "kraken-ohlcvt"},
        headers={"Content-Type": "application/octet-stream"},
        content=DATA.read_bytes().replace(b"95,102", b"96,102"),
    )
    assert second.status_code == 201
    options = {"horizons": [1], "additional": [second.json()["id"]]}
    saved = await api.post(
        "/api/v1/fee-profiles",
        json=dict(
            name="Minimum",
            market="spot-EUR",
            costs=dict(commission_bps="1", minimum_fee="1", spread_bps="0", slippage_bps="0"),
        ),
    )
    sized = dict(id=saved.json()["id"], reference_price="100", quantity="10")
    unsafe = await api.post(
        path, json={"dataset_id": key, "robustness": options, "fee_profile": sized}
    )
    assert unsafe.status_code == 422
    response = await api.post(
        path, json={"dataset_id": key, "robustness": options, "cost_bps": "8"}
    )
    assert response.status_code == 200
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + response.json()["id"] + "/report")).json()
    assert [a["instrument"] for a in report["assets"]] == ["BTC/EUR", "ETH/EUR"]

    other = second.json()["id"]
    base = {"dataset_id": key, "robustness": options, "fee_profile": sized}
    for invalid in [{}, {key: "10"}, {other: "-1"}, {other: "10000"}, {other: {"id": sized["id"]}}]:
        assert (await api.post(path, json={**base, "additional_costs": invalid})).status_code == 422
    separate = await api.post(
        path, json={**base, "additional_costs": {other: {**sized, "quantity": "5"}}}
    )
    assert separate.status_code == 200
    job_id = separate.json()["id"]
    manual = await api.post(
        path,
        json={
            "dataset_id": key,
            "robustness": options,
            "cost_bps": "20.00",
            "additional_costs": {other: "40.0"},
        },
    )
    assert manual.json()["id"] == job_id != response.json()["id"]
    from unittest.mock import patch

    from app.modules import pattern_worker

    with patch.object(pattern_worker, "evaluate", wraps=pattern_worker.evaluate) as evaluate:
        assert process_pattern(sessions)
        assert [call.args[4] for call in evaluate.call_args_list] == [20, 40]
    config = (await api.get(f"{path}/{job_id}/report")).json()["config"]
    assert config["additional_costs"] == {other: "40"}
    assert config["cost_bps"] == "20"
    origins = f"/api/v1/fee-profiles/origins/patterns/{job_id}"
    entries = (await api.get(origins)).json()
    assert len(entries) == 1
    assert entries[0]["profiles"][key]["choice"] == sized
    assert entries[0]["profiles"][other]["cost_bps"] == "40.0000"
    shared = dict(dataset_id=key, robustness=options, rate_reference=sized)
    assert (await api.post(path, json={**shared, "cost_bps": "19"})).status_code == 422
    common = (await api.post(path, json={**shared, "cost_bps": "20"})).json()
    audit = (await api.get(f"/api/v1/fee-profiles/origins/patterns/{common['id']}")).json()
    assert audit[0]["profiles"][key]["shared_with"] == [other]
    assert other not in audit[0]["profiles"]


@pytest.mark.asyncio
async def test_pattern_only_archive_is_isolated(environment: Environment) -> None:
    from app.modules.pattern_archive import register, unpack
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment

    def bundle(times: list[int]) -> bytes:
        raw = BytesIO()
        with ZipFile(raw, "w") as archive:
            archive.writestr(
                "metadata.json",
                json.dumps(
                    {
                        "format": "pattern-hourly",
                        "symbol": "TEST/EUR",
                        "source": "fixture",
                        "sha256": "a" * 64,
                    }
                ),
            )
            archive.writestr(
                "bars.csv", "".join(f"{t},{t + 3600},10,12,8,11,30,0\n" for t in times)
            )
        return raw.getvalue()

    raw = bundle([0, 3600, 10800])
    assert [x.reset for x in unpack(raw)[2]] == [False, False, True]
    for stamps in ([0, 0], [3600, 0], [0, 3601]):
        with pytest.raises(ValueError):
            unpack(bundle(stamps))
    with sessions.begin() as db:
        key = register(db, raw)
        assert register(db, raw) == key
    assert not (await api.get("/api/v1/datasets")).json()["items"]
    assert (await api.get("/api/v1/datasets?include_patterns=true")).json()["items"][0]["id"] == key
    for route, body in [
        (RUNS, await submission(api)),
        ("/api/v1/experiments", await experiment_submission(api)),
    ]:
        response = await api.post(route, json={**body, "dataset_id": key})
        assert response.status_code == 422
    path = "/api/v1/patterns"
    job = (await api.post(path, json={"dataset_id": key, "cost_bps": "8"})).json()
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + job["id"] + "/report")).json()
    assert report["config"]["bars"] == 3


@pytest.mark.asyncio
async def test_linked_context_submission_and_report(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    target = (await submission(api))["dataset_id"]
    path = "/api/v1/patterns"
    external = await api.post(
        "/api/v1/datasets",
        params={"instrument": "ETH/EUR", "source_format": "kraken-ohlcvt"},
        headers={"Content-Type": "application/octet-stream"},
        content=DATA.read_bytes(),
    )
    rule = {"dataset_id": external.json()["id"], "condition": "trend_up@4h:1:0"}
    body = {
        "dataset_id": target,
        "combination": ["doji"],
        "contexts": [rule],
        "cost_bps": "8",
        "robustness": {"horizons": [1]},
    }
    for invalid in [
        {"contexts": [rule, rule]},
        {"combination": []},
        {"robustness": None},
        {"contexts": [{**rule, "dataset_id": target}]},
        {"contexts": [{**rule, "max_age_minutes": -1}]},
        {"contexts": [{**rule, "condition": "doji@5m:1:0"}]},
        {"robustness": {"horizons": [1], "additional": [rule["dataset_id"]]}},
    ]:
        assert (await api.post(path, json={**body, **invalid})).status_code == 422
    response = await api.post(path, json=body)
    assert response.status_code == 200
    key = response.json()["id"]
    assert (
        key == (await api.post(path, json={**body, "combination": ["doji@base:1:0"]})).json()["id"]
    )
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + key + "/report")).json()
    preview = (await api.post(path + "/capacity", json=body)).json()
    (context,) = preview["contexts"]
    assert context["instrument"] == "ETH/EUR"
    assert (
        context["additional_bars"] == context["minimum_bars"] - external.json()["candle_count"] > 0
    )
    assert not preview["checks"][0]["review_feasible"]
    panel_limits = report["assets"][0]["reports"][0]
    assert preview["family_size"] == report["family_size"]
    assert preview["checks"][0]["embargo"] == panel_limits["gap"]
    assert preview["checks"][0]["block"] == panel_limits["block"]
    assert report["config"]["version"] == 5
    assert report["config"]["context_sources"][0]["id"] == rule["dataset_id"]
    assert report["family_size"] == 328
    panel = report["assets"][0]["reports"][0]
    assert panel["aligned"] == [0, 0]
    row = panel["rows"][0]
    assert row["joint_adjusted"] is None and row["grade"] == "insufficient"
    assert set(row["controls"]) == {"none", "doji", "ETH/EUR|1h|trend_up@4h:1:0"}


@pytest.mark.asyncio
async def test_study_quote_matches_decimal_agent_submission(environment: Environment) -> None:
    api, _ = environment
    path = "/api/v1/fee-profiles"
    costs = dict(commission_bps="0", minimum_fee="1", spread_bps="0", slippage_bps="0")
    order = dict(reference_price="100", quantity="6400")
    profile = dict(market="spot-EUR", costs=costs)
    quote = await api.post(path + "/estimate", json={**profile, **order})
    assert quote.json() == {"cost_bps": "0.0312"}
    assert (await api.get(path)).json() == []
    saved = (await api.post(path, json={**profile, "name": "Rounding"})).json()
    run = await submission(api)
    study = (
        await api.post(
            "/api/v1/patterns",
            json={"dataset_id": run["dataset_id"], "fee_profile": {"id": saved["id"], **order}},
        )
    ).json()
    assert json.loads(study["configuration"])["cost_bps"] == quote.json()["cost_bps"]
    costs.update(
        commission_per_share="0.005",
        maximum_fee_bps="100",
        sell_assessment_bps="0.206",
        sell_assessment_per_share="0.000195",
        maximum_sell_share_assessment="9.79",
        spread_bps="10",
        slippage_bps="5",
    )
    shares = dict(market="us", costs=costs, reference_price="100", quantity="10")
    assert (await api.post(path + "/estimate", json=shares)).json() == {"cost_bps": "40.2255"}
    for invalid in (
        {"quantity": "0"},
        {"quantity": "1.5"},
        {"market": "spot-USD"},
        {"reference_price": None},
    ):
        assert (await api.post(path + "/estimate", json={**shares, **invalid})).status_code == 422
    spot = dict(commission_bps="80", minimum_fee="0", spread_bps="10", slippage_bps="5")
    assert (
        await api.post(path + "/estimate", json={"market": "spot-EUR", "costs": spot})
    ).json() == {"cost_bps": "180.0000"}


@pytest.mark.asyncio
async def test_profile_jobs_freeze_costs_before_queueing(environment: Environment) -> None:
    from app.modules.experiments.worker import process_experiment
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/fee-profiles"
    costs = dict(commission_bps="20", minimum_fee="0", spread_bps="4", slippage_bps="3")
    saved = dict(name="Sample", market="spot-EUR", costs=costs)
    record = (await api.post(path, json=saved)).json()
    key = record["id"]
    assert (await api.post(path, json=saved)).json() == record
    assert (await api.get(path + "?market=us")).json() == []
    assert (await api.get(path)).json() == [record]
    profile = {"id": key}
    run = await submission(api)
    params = run["parameters"]
    assert isinstance(params, dict)
    assert (await api.post(RUNS, json={**run, "fee_profile": profile})).status_code == 422
    params.pop("costs")
    created = (await api.post(RUNS, json={**run, "fee_profile": profile})).json()
    params["costs"] = costs
    assert (await api.post(RUNS, json=run)).json()["id"] == created["id"]
    experiment = await experiment_submission(api)
    config = experiment["configuration"]
    assert isinstance(config, dict)
    config["parameters"].pop("costs")
    experiments = "/api/v1/experiments"
    batch = (await api.post(experiments, json={**experiment, "fee_profile": profile})).json()
    config["parameters"]["costs"] = costs
    assert (await api.post(experiments, json=experiment)).json()["id"] == batch["id"]
    patterns = "/api/v1/patterns"
    base = {"dataset_id": run["dataset_id"]}
    linked = {**base, "fee_profile": profile}
    study = (await api.post(patterns, json=linked)).json()
    assert (await api.post(patterns, json={**base, "cost_bps": "50"})).json()["id"] == study["id"]
    assert (await api.post(patterns, json={**linked, "cost_bps": "50"})).status_code == 422
    assert (await api.post(patterns, json=base)).status_code == 422
    changed = {**saved, "costs": {**costs, "minimum_fee": "1"}}
    assert (await api.post(path, json=changed)).status_code == 409
    updated = (await api.post(path, json={**changed, "replace_id": key})).json()
    assert updated["id"] != key
    assert (await api.post(patterns, json=linked)).status_code == 422
    assert (await api.post(path, json={**changed, "replace_id": key})).status_code == 409
    newer = {"id": updated["id"]}
    assert (await api.post(patterns, json={**base, "fee_profile": newer})).status_code == 422
    sized = {**newer, "reference_price": "100", "quantity": "1"}
    estimate = (await api.post(patterns, json={**base, "fee_profile": sized})).json()
    assert json.loads(estimate["configuration"])["cost_bps"] == "210"
    assert (await api.post(path + "/" + newer["id"] + "/delete", json=newer)).status_code == 200
    assert (await api.get(path)).json() == []
    for kind, job in [("runs", created), ("experiments", batch), ("patterns", study)]:
        records = (await api.get(f"{path}/origins/{kind}/{job['id']}")).json()
        assert len(records) == 1
        target = experiment if kind == "experiments" else run
        snapshot = records[0]["profiles"][target["dataset_id"]]
        assert snapshot["profile"] == record
        assert snapshot["effective_costs"] == costs
    audit = (await api.get(f"{path}/origins/patterns/{estimate['id']}")).json()
    assert audit[0]["profiles"][run["dataset_id"]]["choice"] == sized
    other = (await api.post(path, json={**saved, "name": "Identical costs"})).json()
    equivalent = {**base, "fee_profile": {"id": other["id"]}}
    for _ in range(2):
        assert (await api.post(patterns, json=equivalent)).json()["id"] == study["id"]
    origins = (await api.get(f"{path}/origins/patterns/{study['id']}")).json()
    assert len(origins) == 2
    assert {s["profiles"][run["dataset_id"]]["profile"]["id"] for s in origins} == {
        key,
        other["id"],
    }
    assert (await api.get(f"{path}/origins/experiments/{study['id']}")).json() == []
    assert process_pattern(sessions)
    assert process_next(sessions)
    assert process_experiment(sessions)
    for endpoint, job in [(RUNS, created), (experiments, batch)]:
        assert (await api.get(endpoint + "/" + job["id"])).json()["status"] == "completed"


@pytest.mark.asyncio
async def test_profile_import_preserves_conflicts_and_rejects_bad_costs(
    environment: Environment,
) -> None:
    api, _ = environment
    path = "/api/v1/fee-profiles"
    costs = dict(commission_bps="20", minimum_fee="0", spread_bps="4", slippage_bps="3")
    data = dict(name="Broker", market="us", costs=costs)
    first = (await api.post(path, json=data)).json()
    incoming = {**data, "legacy": True, "costs": {**costs, "spread_bps": "6"}}
    imported = (await api.post(path, json=incoming)).json()
    assert first["name"] != imported["name"]
    assert (await api.post(path, json=incoming)).json() == imported
    assert len((await api.get(path)).json()) == 2
    for extra in [{"spread_bps": "-1"}, {"slippage_bps": "10000"}, {"bad": "1"}]:
        assert (await api.post(path, json={**data, "costs": {**costs, **extra}})).status_code == 422
    request = await submission(api)
    request["fee_profile"] = {"id": first["id"]}
    params = request["parameters"]
    assert isinstance(params, dict)
    params.pop("costs")
    assert (await api.post(RUNS, json=request)).status_code == 422


@pytest.mark.asyncio
async def test_registered_attempt_budget_is_atomic_and_retries_are_free(
    environment: Environment,
) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/patterns"
    key = (await submission(api))["dataset_id"]
    plan = {"question": "  BTC    breakout ", "budget": 3, "external": 1}
    body = {"dataset_id": key, "cost_bps": "8", "research_plan": plan}
    preview = await api.post(path + "/capacity", json=body)
    assert preview.json()["family_size"] == 316 * 3
    assert (await api.get(path + "/plans")).json() == []
    assert (await api.post(path, json={**body, "studies": 1})).status_code == 422
    assert (
        await api.post(path, json={**body, "research_plan": {**plan, "external": 3}})
    ).status_code == 422
    first, duplicate = await asyncio.gather(
        api.post(path, json=body), api.post(path, json={**body, "cost_bps": "8.0"})
    )
    assert first.json()["id"] == duplicate.json()["id"]
    assert process_pattern(sessions)
    parent = first.json()["id"]
    report = (await api.get(path + "/" + parent + "/report")).json()
    assert report["config"]["research_plan"]["question"] == "btc breakout"
    assert report["family_size"] == 948
    assert (await api.post(path, json={**body, "parent_id": parent})).json()["id"] == parent
    assert (
        await api.post(
            path, json={**body, "parent_id": parent, "research_plan": None, "studies": 4}
        )
    ).status_code == 422
    variant = {**body, "parent_id": parent, "research_plan": {**plan, "question": "BTC breakout"}}
    contenders = [{**variant, "cost_bps": cost} for cost in ("9", "10")]
    results = await asyncio.gather(*(api.post(path, json=x) for x in contenders))
    assert sorted(x.status_code for x in results) == [200, 409]
    winner = next(i for i, x in enumerate(results) if x.status_code == 200)
    job = results[winner].json()["id"]
    assert (await api.post(path + "/" + job + "/cancel")).json()["status"] == "cancelled"
    assert (await api.post(path, json=contenders[winner])).json()["id"] == job
    assert (
        await api.post(path, json={**body, "research_plan": {**plan, "budget": 4}})
    ).status_code == 409
    assert (await api.get(path + "/plans")).json() == [
        dict(question="btc breakout", budget=3, external=1, local=2, remaining=0)
    ]
    assert len((await api.get(path)).json()) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["runs", "experiments", "patterns"])
async def test_job_actions_preserve_retries_and_archived_reports(
    environment: Environment, kind: str
) -> None:
    from app.modules.experiments.worker import process_experiment
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    payload = await (experiment_submission(api) if kind == "experiments" else submission(api))
    if kind == "patterns":
        payload = {"dataset_id": payload["dataset_id"], "cost_bps": "7"}
    route = f"/api/v1/{kind}"
    visibility = f"/api/v1/datasets/{payload['dataset_id']}/visibility"
    first, duplicate = await asyncio.gather(*(api.post(route, json=payload) for _ in range(2)))
    key = first.json()["id"]
    assert key == duplicate.json()["id"]
    job = route + "/" + key
    assert (await api.post(job + "/cancel")).json()["status"] == "cancelled"
    assert (await api.post(visibility, json={"archived": True})).is_success
    assert (await api.post(job + "/retry")).status_code in (404, 409)
    assert (await api.post(route, json=payload)).status_code == 404
    assert (await api.post(visibility, json={"archived": False})).is_success
    for response in await asyncio.gather(*(api.post(job + "/retry") for _ in range(2))):
        assert response.json()["status"] == "queued"
        assert len(response.json()["retries"]) == 1
        assert response.json()["retries"][0]["status"] == "cancelled"
    worker = {"runs": process_next, "experiments": process_experiment, "patterns": process_pattern}[
        kind
    ]
    assert worker(sessions)
    assert not worker(sessions)
    recorded = await api.get(job + "/report")
    assert recorded.is_success
    assert (await api.post(visibility, json={"archived": True})).is_success
    for action in ("cancel", "retry"):
        result = (await api.post(job + "/" + action)).json()
        assert result["status"] == "completed"
        assert len(result["retries"]) == 1
    assert (await api.get(job + "/report")).content == recorded.content


@pytest.mark.asyncio
async def test_late_run_cannot_publish_after_cancellation_and_reclaim(
    environment: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.jobs import claim, retry
    from app.modules.runs import worker
    from app.modules.runs.model import RunSummaryRecord

    api, sessions = environment
    key = (await api.post(RUNS, json=await submission(api))).json()["id"]
    original = worker.run_normalized

    def race(*args):
        with sessions.begin() as db:
            db.execute(update(RunRecord).where(RunRecord.id == key).values(status="cancelled"))
            retry(db, db.get_one(RunRecord, key))
        assert claim(sessions, RunRecord) is not None
        return original(*args)

    with monkeypatch.context() as patch:
        patch.setattr(worker, "run_normalized", race)
        assert process_next(sessions)
    with sessions() as db:
        row = db.get_one(RunRecord, key)
        assert row.status == "running" and row.report is None
        assert db.get(RunSummaryRecord, key) is None
    recover_interrupted(sessions)
    assert process_next(sessions)
    assert (await api.get(f"{RUNS}/{key}/report")).is_success


@pytest.mark.asyncio
async def test_study_cursor_survives_ties_completions_and_new_jobs(
    environment: Environment,
) -> None:
    from app.modules.pattern_model import PatternJob

    api, sessions = environment
    key = (await submission(api))["dataset_id"]
    path = "/api/v1/patterns"

    def study(i: int) -> PatternJob:
        return PatternJob(
            id=f"{i:064x}",
            dataset_id=key,
            created_at="2025-01-01",
            configuration="{}",
            status="queued",
        )

    with sessions.begin() as db:
        db.add_all(study(i) for i in range(60, 113))
    first = (await api.get(path)).json()
    assert [r["id"] for r in first] == [study(i).id for i in range(60, 110)]
    with sessions.begin() as db:
        db.add_all(study(i) for i in range(60))
        db.get_one(PatternJob, study(70).id).status = "completed"

    async def ids(**params: str) -> list[str]:
        return [r["id"] for r in (await api.get(path, params=params)).json()]

    assert await ids(before=first[-1]["id"]) == [study(i).id for i in range(110, 113)]
    fresh = await ids(after=first[0]["id"])
    assert fresh == [study(i).id for i in range(10, 60)]
    assert await ids(after=fresh[0]) == [study(i).id for i in range(10)]
    assert await ids(offset="50") == [study(i).id for i in range(50, 100)]
    changes = (await api.get(path, params={"watch": [study(70).id, study(110).id]})).json()
    assert [x["status"] for x in changes] == ["completed", "queued"]
    assert (await api.get(path, params={"before": "unknown"})).status_code == 404
    assert (await api.get(path, params={"after": fresh[0], "offset": 1})).status_code == 422
    assert (await api.get(path, params={"watch": [fresh[0]] * 51})).status_code == 422


@pytest.mark.asyncio
async def test_study_preview_preserves_full_evidence_and_coordinates(
    environment: Environment,
) -> None:
    from app.modules.pattern_model import PatternJob

    api, sessions = environment
    key = (await submission(api))["dataset_id"]
    effect = dict(net=2.4, excess=-0.08, pairs=61, blocks=36)
    row = dict(
        pattern="doji",
        horizon=5,
        side="long",
        grade="unconfirmed",
        validation=[effect],
        discovery=[effect],
        review_ready=False,
        grouped_adjusted=None,
    )
    other = {**row, "pattern": "pin_bar"}
    full = json.dumps({"assets": [{"reports": [{"rows": []}, {"rows": [row, other]}]}]})
    with sessions.begin() as db:
        db.add(
            PatternJob(
                id=key,
                dataset_id=key,
                status="completed",
                created_at="2025-01-01",
                configuration="{}",
                report=full,
            )
        )
    path = f"/api/v1/patterns/{key}/report"
    preview = (await api.get(path + "?summary=true")).json()["assets"][0]["reports"][1]["rows"][1]
    assert preview["detail"] == "0.1.1"
    assert preview["validation"] == [dict(net=2.4, excess=-0.08, pairs=61)]
    assert "discovery" not in preview
    assert (await api.get(path + "?finding=" + preview["detail"])).json() == other
    assert (await api.get(path + "?finding=0.1.2")).status_code == 404
    assert (await api.get(path + "?finding=0.1.-1")).status_code == 422
    assert (await api.get(path + "?finding=0.1.0&summary=true")).status_code == 422
    assert (await api.get(path)).text == full


@pytest.mark.asyncio
async def test_equity_pattern_calendar_provenance(environment: Environment) -> None:
    from hashlib import sha256

    from app.modules.pattern_archive import register
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    days = ["2024-07-02", "2024-07-03", "2024-07-05"]
    hours = {
        day: [day + "T13:30Z", day + ("T17:00Z" if day == days[1] else "T20:00Z")] for day in days
    }
    calendar = json.dumps(
        dict(
            series=dict(
                schema_version=1,
                symbol="TEST",
                sessions=days,
                calendar_source="synthetic",
                corporate_actions=dict(source="fixture", splits=[], dividends=[]),
            ),
            market_hours=hours,
        )
    ).encode()
    digest = sha256(calendar).hexdigest()
    bars = "".join(
        f"{int(datetime.fromisoformat(a).timestamp())},{int(datetime.fromisoformat(b).timestamp())},10,12,8,11,30,0\n"
        for a, b in hours.values()
    )
    for checked in (False, True):
        raw = BytesIO()
        meta = dict(
            symbol="TEST", kind="EQUITY", format="pattern-daily", sha256="a" * 64, source="fixture"
        )
        with ZipFile(raw, "w") as archive:
            if checked:
                archive.writestr("calendar.json", calendar)
                meta.update(
                    schema_version=2,
                    calendar_sha256=digest,
                    adjustment="raw",
                    availability="assumed_at_bar_close",
                )
            archive.writestr("metadata.json", json.dumps(meta))
            archive.writestr("bars.csv", bars)
        with sessions.begin() as db:
            key = register(db, raw.getvalue(), allow_legacy_calendar=not checked)
            assert register(db, raw.getvalue()) == key
        path = "/api/v1/patterns"
        for options in ({}, {"robustness": {"horizons": [1]}}):
            job = (
                await api.post(path, json={"dataset_id": key, "cost_bps": "8", **options})
            ).json()
            assert process_pattern(sessions)
            report = (await api.get(path + "/" + job["id"] + "/report")).json()
            config = report["config"]
            assert config["evidence_version"] == 4
            expected = digest if checked else None
            if options:
                assert config["calendars"] == {key: expected}
            else:
                assert config["calendar_sha256"] == expected


@pytest.mark.asyncio
async def test_pattern_progress_and_sanitized_retry(
    environment: Environment, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from app.modules import pattern_worker
    from app.modules.pattern_model import PatternJob

    api, sessions = environment
    payload = {"dataset_id": (await submission(api))["dataset_id"], "cost_bps": "7"}
    key = (await api.post("/api/v1/patterns", json=payload)).json()["id"]
    path = f"/api/v1/patterns/{key}"
    observed = []

    def fail(*args, **kwargs):
        with sessions() as reader:
            observed.append(reader.get_one(PatternJob, key).progress)
        raise ValueError("private sentinel")

    with monkeypatch.context() as patch:
        patch.setattr(pattern_worker, "study", fail)
        assert pattern_worker.process_pattern(sessions)
    failed = await api.get(path)
    assert "private sentinel" not in failed.text + caplog.text
    assert observed == [{"phase": "scanning", "completed": 0, "total": 1}]
    assert failed.json()["error_code"] == "scanning_failed"
    retry = (await api.post(path + "/retry")).json()
    assert retry["progress"] is None and retry["error_code"] is None
    assert retry["retries"][0]["progress"] == observed[0]
    assert retry["retries"][0]["error_code"] == "scanning_failed"
    assert pattern_worker.process_pattern(sessions)
    assert (await api.get(path)).json()["progress"] == {
        "phase": "completed",
        "completed": 1,
        "total": 1,
    }


@pytest.mark.asyncio
async def test_exact_pattern_family_is_atomic_and_immutable(environment: Environment) -> None:
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    path = "/api/v1/patterns"
    freeze = path + "/preregister"
    key = (await submission(api))["dataset_id"]
    plan = {"question": "price stress", "budget": 3, "external": 1}
    base = {"dataset_id": key, "research_plan": plan}
    first, second, third = [{**base, "cost_bps": rate} for rate in ("8", "9", "10")]
    for invalid in ([first], [first, {**first, "cost_bps": "8.00"}], [first, base]):
        assert (await api.post(freeze, json=invalid)).status_code == 422
    assert (await api.get(path)).json() == []
    families = [[first, second], [first, third]]
    results = await asyncio.gather(*(api.post(freeze, json=family) for family in families))
    assert sorted(x.status_code for x in results) == [200, 409]
    i = next(i for i, x in enumerate(results) if x.status_code == 200)
    original = results[i].json()
    ids = [row["id"] for row in original]
    assert len((await api.get(path)).json()) == 2
    (saved,) = (await api.get(path + "/plans")).json()
    digest = saved["preregistration"]
    assert saved["remaining"] == 0
    assert (await api.post(path, json=third)).status_code == 409
    forged = {**first, "research_plan": {**plan, "preregistration": digest}}
    assert (await api.post(path, json=forged)).status_code == 422
    job = path + "/" + ids[0]
    await api.post(job + "/cancel")
    replay = (await api.post(freeze, json=families[i][::-1])).json()
    assert [row["id"] for row in replay] == ids[::-1]
    assert replay[-1]["status"] == "cancelled"
    assert (await api.post(job + "/retry")).json()["status"] == "queued"
    for _ in ids:
        assert process_pattern(sessions)
    for identifier in ids:
        report = (await api.get(path + "/" + identifier + "/report")).json()
        assert report["config"]["research_plan"]["preregistration"] == digest
        assert report["family_size"] == 316 * 3
    assert (
        await api.post(
            path, json={**first, "parent_id": ids[0], "research_plan": None, "studies": 3}
        )
    ).status_code == 422
    assert (
        await api.post(
            path, json={**first, "parent_id": ids[0], "research_plan": None, "studies": 4}
        )
    ).is_success


@pytest.mark.asyncio
async def test_capabilities_cover_the_replay_and_research_catalogs(
    environment: Environment,
) -> None:
    from typing import get_args

    from qtrade_adapters.kraken import PAIR_KEYS, PAPER_MAX_LOOKBACK, SourceFormat
    from qtrade_research.backtest import EquitySourceFormat
    from qtrade_research.pattern_archive import PatternFormat

    from app.modules.datasets.model import DatasetRecord, FeeMarket

    api, _ = environment
    catalog = (await api.get("/api/v1/datasets/capabilities")).json()
    strategies = (await api.get("/api/v1/strategies")).json()["items"]
    names = [entry["id"] for entry in strategies]
    assert [entry["id"] for entry in catalog["strategies"]] == names
    assert catalog["paper_max_lookback"] == PAPER_MAX_LOOKBACK
    assert catalog["positions"] == ["flat", "long"]
    assert set(catalog["fee_markets"]) == set(get_args(FeeMarket))
    observed = []
    for row in catalog["histories"]:
        assert row["patterns"] and set(row["fee_markets"]) <= set(catalog["fee_markets"])
        for fmt in row["formats"]:
            observed.append(fmt)
            dataset = DatasetRecord(source_format=fmt)
            if fmt in get_args(PatternFormat):
                with pytest.raises(ValueError):
                    _ = dataset.replay_format
                assert not row["experiments"] and not row["backtests"]
            else:
                assert dataset.replay_format == fmt
                assert row["experiments"] == row["backtests"] == names
            if fmt in get_args(SourceFormat):
                assert set(row["instruments"]) == set(PAIR_KEYS)
                assert "BTC/USD" not in row["instruments"]
                assert row["paper"] == [x["id"] for x in strategies if x["paper_hourly"]]
            else:
                assert not row["paper"]
    assert sorted(observed) == sorted(
        (*get_args(SourceFormat), *get_args(EquitySourceFormat), *get_args(PatternFormat))
    )


def selection(*rows: dict[str, str]) -> dict[str, object]:
    return {"confirm": "delete", "revisions": {r["id"]: r["revision"] for r in rows}}


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["runs", "experiments", "patterns"])
async def test_storage_checks_versions_and_releases_snapshots(
    environment: Environment, kind: str, tmp_path: Path
) -> None:
    from app.modules.experiments.worker import process_experiment
    from app.modules.pattern_worker import process_pattern
    from app.modules.runs.model import RunSummaryRecord

    api, sessions = environment
    data = await (experiment_submission(api) if kind == "experiments" else submission(api))
    if kind == "patterns":
        data = {"dataset_id": data["dataset_id"], "cost_bps": "7"}
    url = "/api/v1/storage/" + kind
    library = "/api/v1/storage/datasets"
    history = (await api.get(library)).json()[0]
    key = (await api.post("/api/v1/" + kind, json=data)).json()["id"]
    queued = (await api.get(url)).json()[0]
    assert queued["blocked"] == "Cancel first"
    assert (await api.post(url + "/delete", json=selection(queued))).status_code == 409
    worker = {"runs": process_next, "experiments": process_experiment, "patterns": process_pattern}[
        kind
    ]
    assert worker(sessions)
    done = (await api.get(url)).json()[0]
    assert not done["blocked"]
    assert (await api.post(url + "/delete", json=selection(queued))).status_code == 409
    assert (await api.post(library + "/delete", json=selection(history))).status_code == 409
    invalid = {"revisions": selection(done)["revisions"]}
    assert (await api.post(url + "/delete", json=invalid)).status_code == 422
    removed = await api.post(url + "/delete", json=selection(done))
    assert removed.json() == {"deleted": 1, "pending_files": 0}
    assert (await api.get(url)).json() == []
    with sessions() as db:
        assert db.get(RunSummaryRecord, key) is None
    folder = tmp_path / "research.sqlite3.market" / history["id"]
    assert folder.exists()
    assert (await api.post(library + "/delete", json=selection(history))).json()[
        "pending_files"
    ] == 0
    assert not folder.exists()
    assert (await api.get(library)).json() == []


@pytest.mark.asyncio
async def test_history_audit_and_registered_context_protection(environment: Environment) -> None:
    from app.modules.datasets.model import DatasetRecord
    from app.modules.history_audit import audit
    from app.modules.pattern_worker import process_pattern

    api, sessions = environment
    target = (await submission(api))["dataset_id"]
    other = await api.post(
        "/api/v1/datasets",
        params={"instrument": "ETH/EUR", "source_format": "kraken-ohlcvt"},
        headers={"Content-Type": "application/octet-stream"},
        content=DATA.read_bytes(),
    )
    with sessions() as db:
        row = db.get_one(DatasetRecord, target)
        result = audit(db, row)
        assert len(result["checks"]) == 35
        assert result["longest_segment"] == row.candle_count
        row.candle_count += 1
        with pytest.raises(ValueError):
            audit(db, row)
    body = {
        "dataset_id": target,
        "combination": ["doji"],
        "cost_bps": "8",
        "contexts": [{"dataset_id": other.json()["id"], "condition": "trend_up@4h:1:0"}],
        "robustness": {"horizons": [1]},
        "research_plan": {"question": "context test", "budget": 1},
    }
    assert (await api.post("/api/v1/patterns", json=body)).is_success
    assert process_pattern(sessions)
    url = "/api/v1/storage/patterns"
    job = (await api.get(url)).json()[0]
    assert job["blocked"] == "Registered attempt"
    assert (await api.post(url + "/delete", json=selection(job))).status_code == 409
    histories = (await api.get("/api/v1/storage/datasets")).json()
    assert len(histories) == 2 and all(r["blocked"] for r in histories)


@pytest.mark.asyncio
async def test_storage_batch_rejects_recreated_job_without_partial_deletion(
    environment: Environment,
) -> None:
    from app.modules.jobs import claim

    api, sessions = environment
    payload = await submission(api)
    key = (await api.post(RUNS, json=payload)).json()["id"]
    original = claim(sessions, RunRecord)
    assert original and original[0] == key
    await api.post(f"{RUNS}/{key}/cancel")
    url = "/api/v1/storage/runs"
    old = (await api.get(url)).json()[0]
    assert (await api.post(url + "/delete", json=selection(old))).is_success
    assert (await api.post(RUNS, json=payload)).json()["id"] == key
    assert claim(sessions, RunRecord) != original
    await api.post(f"{RUNS}/{key}/cancel")
    payload["parameters"]["threshold"] = "101"
    second = (await api.post(RUNS, json=payload)).json()["id"]
    await api.post(f"{RUNS}/{second}/cancel")
    items = (await api.get(url)).json()
    other = next(item for item in items if item["id"] == second)
    assert (await api.post(url + "/delete", json=selection(old, other))).status_code == 409
    assert len((await api.get(url)).json()) == 2
    assert (await api.post(url + "/delete", json=selection(*items))).json()["deleted"] == 2
