import json
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from qtrade_adapters import alpaca
from qtrade_adapters.alpaca import get_session, history
from qtrade_adapters.equities import MINUTE, Observation, Session, parse_minute_bar
from qtrade_adapters.massive import historical_sip
from qtrade_research.alpaca_evidence import Snapshot, compare, read_snapshot, write_snapshot
from qtrade_research.equity_snapshot import load_equity_evidence
from qtrade_research.lean_import import import_lean_session

OPEN = datetime(2026, 11, 27, 14, 30, tzinfo=UTC)
CLOSE = datetime(2026, 11, 27, 18, 0, tzinfo=UTC)
SYMBOLS = ("AAPL",)
SESSION = Session(date(2026, 11, 27), OPEN, CLOSE)
START = OPEN - timedelta(minutes=1)
END = CLOSE + timedelta(minutes=16)
THRESHOLDS = {"AAPL": Decimal("100")}


def bar(timestamp: datetime, closing: str) -> dict[str, str | int]:
    return {"t": timestamp.isoformat(), "o": "100", "h": "105", "l": "95", "c": closing, "v": 500}


def test_lean_import_pins_source_and_requires_complete_trade_minutes() -> None:
    summer_open = datetime(2014, 6, 9, 13, 30, tzinfo=UTC)
    session = Session(summer_open.date(), summer_open, summer_open + 2 * MINUTE)

    def archive(rows: str) -> bytes:
        output = BytesIO()
        with ZipFile(output, "w") as data:
            data.writestr("20140609_aapl_minute_trade.csv", rows)
        return output.getvalue()

    raw = archive(
        "34140000,1000000,1010000,990000,1000000,15\n"
        "34200000,1021234,1030000,1020000,1030000,42\n"
        "34260000,1030000,1040000,1020000,1020000,80\n"
    )
    converted = import_lean_session(raw, "AAPL", session, session.closes_at)
    assert converted == import_lean_session(raw, "AAPL", session, session.closes_at)
    loaded, provider, feed = load_equity_evidence(converted, "AAPL")
    assert (provider, feed) == ("quantconnect", "lean-us-equity")
    assert loaded.candles[0].opened_at == summer_open
    assert loaded.candles[0].opening == Decimal("102.1234")
    assert loaded.candles[0].volume == 42
    with ZipFile(BytesIO(converted)) as data:
        manifest = json.loads(data.read("manifest.json"))
    assert manifest["source_sha256"] == sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="every minute"):
        import_lean_session(
            archive("34260000,1030000,1040000,1020000,1020000,80\n"),
            "AAPL",
            session,
            session.closes_at,
        )
    with pytest.raises(ValueError, match="matching the symbol"):
        import_lean_session(raw, "SPY", session, session.closes_at)


def test_history_uses_calendar_pagination_raw_prices_and_feed() -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if request.url.path == "/v2/calendar":
            return httpx.Response(
                200,
                json=[{"date": "2026-11-27", "open": "09:30", "close": "13:00"}],
            )
        assert params["timeframe"] == "1Min"
        assert params["feed"] == "sip"
        assert params["adjustment"] == "raw"
        assert params["start"] == OPEN.isoformat()
        assert params["asof"] == SESSION.day.isoformat()
        assert params["end"] == (CLOSE - MINUTE).isoformat()
        first = bar(OPEN, "100.123456789")
        if "page_token" not in params:
            return httpx.Response(
                200, json={"bars": {"AAPL": [first]}, "next_page_token": "page-2"}
            )
        assert params["page_token"] == "page-2"
        return httpx.Response(200, json={"bars": {"AAPL": [first, bar(OPEN + 2 * MINUTE, "101")]}})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        assert get_session(client, SESSION.day) == SESSION
        rows = history(client, SESSION, SYMBOLS, "sip")
    assert [row.candle.opened_at for row in rows] == [OPEN, OPEN + 2 * MINUTE]
    assert rows[0].candle.closing == Decimal("100.123456789")
    assert all(row.received_at is None for row in rows)


def test_history_rejects_conflicting_pages_and_closed_days() -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/calendar":
            return httpx.Response(200, json=[])
        revised = "page_token" in request.url.params
        return httpx.Response(
            200,
            json={
                "bars": {"AAPL": [bar(OPEN, "99" if revised else "101")]},
                "next_page_token": None if revised else "retry",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        with pytest.raises(ValueError, match="Conflicting"):
            history(client, SESSION, SYMBOLS, "iex")
        with pytest.raises(ValueError, match="No regular"):
            get_session(client, date(2026, 11, 28))


def test_capture_reconnects_and_retains_revisions(monkeypatch: pytest.MonkeyPatch) -> None:
    current = START
    first = {"T": "b", "S": "AAPL", **bar(OPEN, "101")}
    correction = {"T": "u", "S": "AAPL", **bar(OPEN, "99")}
    greeting = [{"T": "success", "msg": "connected"}]
    authenticated = [{"T": "success", "msg": "authenticated"}]
    subscribed = [{"T": "subscription", "bars": ["AAPL"], "updatedBars": ["AAPL"]}]
    phases = iter(((first,), (first, correction, first)))

    class Socket:
        def __init__(self, events: tuple[dict[str, object], ...]) -> None:
            self.events: Iterator[tuple[object, datetime]] = iter(
                [(frame, START) for frame in (greeting, authenticated, subscribed)]
                + [(list(events), OPEN + timedelta(minutes=1, seconds=2))]
            )

        def recv(self, timeout: float) -> str:
            nonlocal current
            event = next(self.events, None)
            if event is not None:
                data, timestamp = event
                current = max(current, timestamp)
                return json.dumps(data)
            if current < OPEN + timedelta(minutes=1, seconds=4):
                current = OPEN + timedelta(minutes=1, seconds=4)
                raise OSError("simulated disconnect")
            current = CLOSE + MINUTE
            raise TimeoutError

        def send(self, message: str) -> None:
            assert json.loads(message) == {
                "action": "subscribe",
                "bars": ["AAPL"],
                "updatedBars": ["AAPL"],
            }

    @contextmanager
    def connect(url: str, **options: object) -> Iterator[Socket]:
        assert url.endswith("/v2/iex")
        assert options["additional_headers"] == {"test-header": "fixture"}
        yield Socket(next(phases))

    monkeypatch.setattr(alpaca, "connect", connect)
    monkeypatch.setattr(alpaca, "sleep", lambda _: None)
    outcome = alpaca.capture_iex(
        SESSION, SYMBOLS, {"test-header": "fixture"}, clock=lambda: current
    )

    assert outcome.reconnects == 1
    assert not outcome.interrupted
    assert [item.candle.closing for item in outcome.observations] == [101, 99, 101]
    assert outcome.ended_at == CLOSE + MINUTE


def test_parquet_and_cli_preserve_missing_bars_and_decision_time(tmp_path: Path) -> None:
    boundary = OPEN + 14 * MINUTE
    first = parse_minute_bar(bar(boundary, "101"))
    revised = parse_minute_bar(bar(boundary, "99"))
    streamed = Snapshot(
        SESSION,
        "iex",
        "stream",
        SYMBOLS,
        (
            Observation("AAPL", first, first.closed_at + timedelta(seconds=1)),
            Observation("AAPL", revised, first.closed_at + timedelta(seconds=31)),
        ),
        START,
        END,
        reconnects=1,
    )
    reference = Snapshot(
        SESSION, "sip", "history", SYMBOLS, (Observation("AAPL", revised, None),), CLOSE, END
    )
    iex, sip = tmp_path / "iex", tmp_path / "sip"
    write_snapshot(iex, streamed)
    write_snapshot(sip, reference)
    assert read_snapshot(iex) == streamed
    with pytest.raises(ValueError, match="immutable"):
        write_snapshot(iex, streamed)
    report = compare(streamed, reference, 15, THRESHOLDS, 5)[0]
    assert report["signal_disagreements"] == 1
    assert report["comparable_windows"] == 1
    assert report["iex_revisions"] == 1
    assert len(report["iex_missing_minutes"]) == 209
    first_result, last_result = report["windows"][0], report["windows"][-1]
    assert first_result["close_difference_usd"] == Decimal(2)
    assert last_result["target_agrees"] is None
    assert compare(streamed, reference, 15, THRESHOLDS, 40)[0]["signal_disagreements"] == 0

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "qtrade_research.alpaca",
            "compare",
            "--iex",
            str(iex),
            "--sip",
            str(sip),
            "--interval",
            "15m",
            "--threshold",
            "AAPL=100",
        ],
        capture_output=True,
        check=True,
    )
    assert json.loads(result.stdout)["results"][0]["signal_disagreements"] == 1
    parquet = iex / "bars.parquet"
    parquet.write_bytes(parquet.read_bytes() + b"corrupt")
    with pytest.raises(ValueError, match="checksum"):
        read_snapshot(iex)


def test_compare_series_aggregates_matched_dates_in_market_order(tmp_path: Path) -> None:
    regular = Session(
        date(2026, 11, 30),
        datetime(2026, 11, 30, 14, 30, tzinfo=UTC),
        datetime(2026, 11, 30, 21, 0, tzinfo=UTC),
    )
    pairs = []
    for session, interrupted in ((regular, False), (SESSION, True)):
        opened = session.opens_at + 14 * MINUTE
        iex_bar, sip_bar = (parse_minute_bar(bar(opened, price)) for price in ("101", "99"))
        iex = tmp_path / f"{session.day}-iex"
        sip = tmp_path / f"{session.day}-sip"
        write_snapshot(
            iex,
            Snapshot(
                session,
                "iex",
                "stream",
                SYMBOLS,
                (Observation("AAPL", iex_bar, iex_bar.closed_at),),
                session.opens_at,
                session.closes_at + MINUTE,
                interrupted=interrupted,
            ),
        )
        write_snapshot(
            sip,
            Snapshot(
                session,
                "sip",
                "history",
                SYMBOLS,
                (Observation("AAPL", sip_bar, None),),
                session.closes_at,
                session.closes_at + MINUTE,
            ),
        )
        pairs.append(["--pair", str(iex), str(sip)])

    command = [
        sys.executable,
        "-m",
        "qtrade_research.alpaca",
        "compare-series",
        "--interval",
        "15m",
        "--threshold",
        "AAPL=100",
    ]
    first = subprocess.check_output([*command, *pairs[0], *pairs[1]])
    assert first == subprocess.check_output([*command, *pairs[1], *pairs[0]])
    report = json.loads(first)
    assert [session["session"] for session in report["sessions"]] == ["2026-11-27", "2026-11-30"]
    assert report["interrupted_sessions"] == ["2026-11-27"]
    assert report["results"] == [
        {
            "symbol": "AAPL",
            "threshold_usd": "100",
            "expected_minutes": 600,
            "iex_missing_minutes": 598,
            "sip_missing_minutes": 598,
            "iex_revisions": 0,
            "total_windows": 40,
            "comparable_windows": 2,
            "signal_disagreements": 2,
        }
    ]
    duplicate = subprocess.run([*command, *pairs[0], *pairs[0]], capture_output=True, check=False)
    assert duplicate.returncode == 2
    assert b"Provide each market date once" in duplicate.stderr
    assert not duplicate.stdout


def test_empty_capture_preserves_evidence_and_short_session_windows(tmp_path: Path) -> None:
    snapshot = Snapshot(SESSION, "iex", "stream", SYMBOLS, (), START, END, interrupted=True)
    output = tmp_path / "empty"
    write_snapshot(output, snapshot)
    assert read_snapshot(output) == snapshot
    reference = replace(snapshot, feed="sip", origin="history", interrupted=False)
    hourly = compare(snapshot, reference, 60, THRESHOLDS, 5)[0]
    assert [window["expected_minutes"] for window in hourly["windows"]] == [60, 60, 60, 30]
    assert hourly["comparable_windows"] == 0


def test_massive_reference_keeps_provider_and_unadjusted_minutes(tmp_path: Path) -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.massive.com"
        assert "/AAPL/range/1/minute/" in request.url.path
        assert request.url.params["adjusted"] == "false"
        payload = {**bar(OPEN, "100.123456789"), "t": int(OPEN.timestamp()) * 1000}
        return httpx.Response(
            200, json={"ticker": "AAPL", "adjusted": False, "status": "OK", "results": [payload]}
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        observations = historical_sip(client, SESSION, SYMBOLS)
    snapshot = Snapshot(
        SESSION, "sip", "history", SYMBOLS, observations, CLOSE, END, provider="massive"
    )
    target = tmp_path / "massive"
    write_snapshot(target, snapshot)
    loaded = read_snapshot(target)
    assert loaded == snapshot
    assert loaded.provider == "massive"
    assert loaded.observations[0].candle.closing == Decimal("100.123456789")


def test_collect_series_uses_one_calendar_and_preserves_a_shortened_session() -> None:
    from qtrade_research.alpaca import collect_series
    from qtrade_research.equity_series import load_equity_series

    calendar = [
        {"date": "2026-11-27", "open": "09:30", "close": "13:00"},
        {"date": "2026-11-30", "open": "09:30", "close": "16:00"},
    ]
    paths = []

    def reply(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        params = request.url.params
        if request.url.path == "/v2/calendar":
            assert params["start"] == "2026-11-27"
            assert params["end"] == "2026-11-30"
            return httpx.Response(200, json=calendar)
        if request.url.path == "/v1/corporate-actions":
            assert params["symbols"] == "AAPL"
            assert params["start"] < "2026-11-27"
            return httpx.Response(
                200,
                json={
                    "corporate_actions": {
                        "forward_splits": [
                            {
                                "symbol": "AAPL",
                                "ex_date": "2026-11-30",
                                "new_rate": 2,
                                "old_rate": 1,
                            }
                        ],
                        "cash_dividends": [
                            {
                                "symbol": "AAPL",
                                "ex_date": "2026-11-30",
                                "payable_date": "2026-12-01",
                                "rate": 0.125,
                                "id": "dividend-fixture",
                                "currency": "USD",
                            }
                        ],
                        "stock_mergers": [{"effective_date": "2026-12-01"}],
                    },
                    "next_page_token": None,
                },
            )
        begin = datetime.fromisoformat(params["start"])
        end = datetime.fromisoformat(params["end"])
        assert params["feed"] == "sip"
        assert params["adjustment"] == "raw"
        return httpx.Response(
            200,
            json={
                "bars": {
                    "AAPL": [
                        bar(begin + MINUTE * i, "100") for i in range((end - begin) // MINUTE + 1)
                    ]
                }
            },
        )

    actions = {
        "source": "fixture",
        "splits": [{"effective_date": "2026-11-30", "old_shares": 1, "new_shares": 2}],
        "dividends": [],
    }
    start, end = SESSION.day, date(2026, 11, 30)
    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        raw, count = collect_series(client, start, end, "AAPL", "sip", None)
        assert count == 2
        sessions = load_equity_series(raw, "AAPL")
        assert [len(session.candles) for session in sessions] == [210, 390]
        assert sessions[0].candles[-1].closed_at == CLOSE
        assert sessions[1].split is not None
        assert sessions[1].split.new_shares == 2
        assert sessions[1].dividends[0].amount_per_share == Decimal("0.125")
        assert paths.count("/v1/corporate-actions") == 1
        assert paths.count("/v2/calendar") == 1
        assert paths.count("/v2/stocks/bars") == 2
        calendar.reverse()
        with pytest.raises(ValueError, match="unordered"):
            collect_series(client, start, end, "AAPL", "sip", actions)
