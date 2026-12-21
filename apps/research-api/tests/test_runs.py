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
        adjusted = (await api.get(path + "&adjusted=true")).json()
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
    payload = {"dataset_id": data["dataset_id"], "cost_bps": "8", "studies": 2}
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
    response = await api.post(
        path, json={"dataset_id": key, "robustness": options, "cost_bps": "8"}
    )
    assert response.status_code == 200
    assert process_pattern(sessions)
    report = (await api.get(path + "/" + response.json()["id"] + "/report")).json()
    assert [a["instrument"] for a in report["assets"]] == ["BTC/EUR", "ETH/EUR"]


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
