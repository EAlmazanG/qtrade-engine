import argparse
import json
import sys
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict
from zipfile import ZipFile

import duckdb
import httpx
from qtrade_adapters.alpaca import (
    AlpacaError,
    capture_iex,
    corporate_actions,
    get_session,
    get_sessions,
    history,
)
from qtrade_adapters.equities import MARKET_ZONE, Feed, Session, validate_symbols
from qtrade_adapters.massive import historical_sip

from qtrade_research.alpaca_evidence import (
    Origin,
    Provider,
    Snapshot,
    SnapshotProvider,
    SymbolComparison,
    compare,
    digest,
    read_snapshot,
    write_snapshot,
)
from qtrade_research.backtest import encode_json
from qtrade_research.equity_series import (
    MAX_MANIFEST_BYTES,
    pack_equity_series,
    parse_series_metadata,
    write_series,
)
from qtrade_research.market_credentials import (
    MarketCredentials,
    environment_credentials,
    read_credentials,
)

INTERVALS: dict[str, Literal[15, 60, "day"]] = {"15m": 15, "1h": 60, "1d": "day"}


def collect_history(
    day: date,
    symbols: tuple[str, ...],
    feed: Feed,
    provider: Provider,
    credentials: MarketCredentials,
) -> Snapshot:
    if provider == "massive" and feed != "sip":
        raise ValueError("Massive supplies the historical SIP reference")
    started = datetime.now(UTC)
    with httpx.Client(headers=credentials.alpaca_headers(), timeout=15, trust_env=False) as client:
        session = get_session(client, day)
        _require_completed(session, started)
        if provider == "massive":
            if started.astimezone(MARKET_ZONE).date() <= session.day:
                raise ValueError("Massive Basic history is available after midnight New York time")
            with httpx.Client(
                headers=credentials.massive_headers(), timeout=15, trust_env=False
            ) as massive:
                bars = historical_sip(massive, session, symbols)
        else:
            bars = history(client, session, symbols, feed)
    return Snapshot(
        session, feed, "history", symbols, bars, started, datetime.now(UTC), provider=provider
    )


def _require_completed(session: Session, started: datetime) -> None:
    if started < session.closes_at:
        raise AlpacaError("Download historical evidence after the regular session closes")


def collect_series(
    client: httpx.Client,
    start: date,
    end: date,
    symbol: str,
    feed: Feed,
    actions: object,
    *,
    massive: httpx.Client | None = None,
) -> tuple[bytes, int]:
    symbols = validate_symbols([symbol])
    if not 0 <= (end - start).days < 31:
        raise ValueError("An equity series download requires a date range of at most 31 days")
    sessions = get_sessions(client, start, end)
    if not sessions:
        raise ValueError("No regular US equity sessions in the requested range")
    now = datetime.now(UTC)
    _require_completed(sessions[-1], now)
    if massive is not None:
        if feed != "sip":
            raise ValueError("Massive supplies the historical SIP reference")
        if len(sessions) > 5:
            raise ValueError("Request up to five market sessions per Massive import")
        if now.astimezone(MARKET_ZONE).date() <= sessions[-1].day:
            raise ValueError("Massive history is available after midnight New York time")
    if actions is None:
        actions = corporate_actions(client, start, end, symbol)
    metadata = encode_json(
        {
            "schema_version": 1,
            "symbol": symbol,
            "calendar_source": "Alpaca Paper regular market calendar",
            "sessions": [session.day.isoformat() for session in sessions],
            "corporate_actions": actions,
        }
    ).encode()
    parse_series_metadata(metadata, symbol)
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        for session in sessions:
            started = datetime.now(UTC)
            if massive is None:
                bars = history(client, session, symbols, feed)
            else:
                bars = historical_sip(massive, session, symbols)
            if len(bars) != (session.closes_at - session.opens_at).total_seconds() // 60:
                raise ValueError(f"Incomplete minute coverage for {session.day.isoformat()}")
            snapshot = Snapshot(
                session,
                feed,
                "history",
                symbols,
                bars,
                started,
                datetime.now(UTC),
                provider="alpaca" if massive is None else "massive",
            )
            folder = root / session.day.isoformat()
            write_snapshot(folder, snapshot)
            with ZipFile(folder.with_suffix(".zip"), "w") as archive:
                for name in ("manifest.json", "bars.parquet"):
                    archive.write(folder / name, name)
        return pack_equity_series(metadata, root, symbol), len(sessions)


def _series(arguments: argparse.Namespace) -> dict[str, object]:
    credentials = (
        read_credentials(sys.stdin.buffer, massive=False)
        if arguments.credentials_stdin
        else environment_credentials(massive=False)
    )
    with arguments.actions.open("rb") as source:
        payload = source.read(MAX_MANIFEST_BYTES + 1)
    if len(payload) > MAX_MANIFEST_BYTES:
        raise ValueError("Corporate action metadata exceeds 64 KiB")
    actions = json.loads(payload)
    with httpx.Client(headers=credentials.alpaca_headers(), timeout=15, trust_env=False) as client:
        raw, sessions = collect_series(
            client, arguments.start, arguments.end, arguments.symbol, arguments.feed, actions
        )
    write_series(arguments.output, raw)
    return {
        "output": str(arguments.output),
        "sessions": sessions,
        "symbol": arguments.symbol,
        "feed": arguments.feed,
        "sha256": digest(arguments.output),
    }


def _snapshot(arguments: argparse.Namespace) -> dict[str, object]:
    symbols = validate_symbols(arguments.symbols)
    needs_massive = arguments.command == "history" and arguments.provider == "massive"
    credentials = (
        read_credentials(sys.stdin.buffer, massive=needs_massive)
        if arguments.credentials_stdin
        else environment_credentials(massive=needs_massive)
    )
    if arguments.command == "history":
        snapshot = collect_history(
            arguments.date, symbols, arguments.feed, arguments.provider, credentials
        )
    else:
        headers = credentials.alpaca_headers()
        with httpx.Client(headers=headers, timeout=15, trust_env=False) as client:
            session = get_session(client, arguments.date)
        captured = capture_iex(session, symbols, headers)
        snapshot = Snapshot(
            session,
            "iex",
            "stream",
            symbols,
            captured.observations,
            captured.started_at,
            captured.ended_at,
            captured.reconnects,
            captured.interrupted,
        )
    identifier = write_snapshot(arguments.output, snapshot)
    return {
        "snapshot_id": identifier,
        "observations": len(snapshot.observations),
        "feed": snapshot.feed,
        "provider": snapshot.provider,
        "origin": snapshot.origin,
        "session": snapshot.session.day.isoformat(),
        "reconnects": snapshot.reconnects,
        "interrupted": snapshot.interrupted,
    }


class SessionComparison(TypedDict):
    schema_version: int
    session: str
    iex_snapshot_id: str
    sip_snapshot_id: str
    iex_origin: Origin
    sip_provider: SnapshotProvider
    iex_reconnects: int
    iex_started_at: datetime
    iex_ended_at: datetime
    iex_interrupted: bool
    interval: str
    decision_delay_seconds: int
    results: list[SymbolComparison]


def _thresholds(values: list[str]) -> dict[str, Decimal]:
    thresholds: dict[str, Decimal] = {}
    for value in values:
        symbol, separator, amount = value.partition("=")
        if not separator or symbol in thresholds:
            raise ValueError("Use one --threshold SYMBOL=PRICE per instrument")
        thresholds[symbol] = Decimal(amount)
    return thresholds


def _compare_pair(
    iex: Path, sip: Path, interval: str, thresholds: dict[str, Decimal], delay: int
) -> SessionComparison:
    candidate = read_snapshot(iex)
    reference = read_snapshot(sip)
    return {
        "schema_version": 1,
        "session": candidate.session.day.isoformat(),
        "iex_snapshot_id": digest(iex / "manifest.json"),
        "sip_snapshot_id": digest(sip / "manifest.json"),
        "iex_origin": candidate.origin,
        "sip_provider": reference.provider,
        "iex_reconnects": candidate.reconnects,
        "iex_started_at": candidate.started_at,
        "iex_ended_at": candidate.ended_at,
        "iex_interrupted": candidate.interrupted,
        "interval": interval,
        "decision_delay_seconds": delay,
        "results": compare(candidate, reference, INTERVALS[interval], thresholds, delay),
    }


def _compare_series(
    pairs: list[tuple[Path, Path]], interval: str, thresholds: dict[str, Decimal], delay: int
) -> dict[str, object]:
    if not 2 <= len(pairs) <= 31:
        raise ValueError("Provide between two and 31 distinct session pairs")
    sessions = sorted(
        (_compare_pair(iex, sip, interval, thresholds, delay) for iex, sip in pairs),
        key=lambda session: session["session"],
    )
    if len({session["session"] for session in sessions}) != len(sessions):
        raise ValueError("Provide each market date once")
    if len({(session["iex_origin"], session["sip_provider"]) for session in sessions}) != 1:
        raise ValueError("Use the same IEX origin and SIP provider in all sessions")
    by_symbol: dict[str, list[SymbolComparison]] = {symbol: [] for symbol in sorted(thresholds)}
    for session in sessions:
        for comparison in session["results"]:
            by_symbol[comparison["symbol"]].append(comparison)
    return {
        "schema_version": 1,
        "interval": interval,
        "decision_delay_seconds": delay,
        "iex_origin": sessions[0]["iex_origin"],
        "sip_provider": sessions[0]["sip_provider"],
        "interrupted_sessions": [
            session["session"] for session in sessions if session["iex_interrupted"]
        ],
        "results": [
            {
                "symbol": symbol,
                "threshold_usd": thresholds[symbol],
                "expected_minutes": sum(row["expected_minutes"] for row in rows),
                "iex_missing_minutes": sum(len(row["iex_missing_minutes"]) for row in rows),
                "sip_missing_minutes": sum(len(row["sip_missing_minutes"]) for row in rows),
                "iex_revisions": sum(row["iex_revisions"] for row in rows),
                "total_windows": sum(len(row["windows"]) for row in rows),
                "comparable_windows": sum(row["comparable_windows"] for row in rows),
                "signal_disagreements": sum(row["signal_disagreements"] for row in rows),
            }
            for symbol, rows in by_symbol.items()
        ],
        "sessions": sessions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect and compare local Alpaca equity data")
    commands = parser.add_subparsers(dest="command", required=True)
    historical = commands.add_parser("history", help="Download one closed regular session")
    historical.add_argument("--feed", choices=("iex", "sip"), required=True)
    historical.add_argument("--provider", choices=("alpaca", "massive"), default="alpaca")
    capture = commands.add_parser("capture", help="Capture IEX until the regular session ends")
    for command in (historical, capture):
        command.add_argument("--date", type=date.fromisoformat, required=True)
        command.add_argument("--symbols", nargs="+", required=True)
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--credentials-stdin", action="store_true", help=argparse.SUPPRESS)
    series = commands.add_parser("history-series", help="Download a closed market date range")
    series.add_argument("--start", type=date.fromisoformat, required=True)
    series.add_argument("--end", type=date.fromisoformat, required=True)
    series.add_argument("--symbol", required=True)
    series.add_argument("--feed", choices=("iex", "sip"), required=True)
    series.add_argument("--actions", type=Path, required=True)
    series.add_argument("--output", type=Path, required=True)
    series.add_argument("--credentials-stdin", action="store_true", help=argparse.SUPPRESS)
    comparison = commands.add_parser("compare", help="Compare IEX with a historical SIP snapshot")
    comparison.add_argument("--iex", type=Path, required=True)
    comparison.add_argument("--sip", type=Path, required=True)
    comparison_series = commands.add_parser(
        "compare-series", help="Compare multiple matched regular sessions"
    )
    comparison_series.add_argument(
        "--pair", type=Path, action="append", nargs=2, metavar=("IEX", "SIP"), required=True
    )
    for command in (comparison, comparison_series):
        command.add_argument("--interval", choices=INTERVALS, required=True)
        command.add_argument("--threshold", action="append", required=True)
        command.add_argument("--decision-delay", type=int, default=5)

    arguments = parser.parse_args()
    try:
        if arguments.command == "compare":
            report = dict(
                _compare_pair(
                    arguments.iex,
                    arguments.sip,
                    arguments.interval,
                    _thresholds(arguments.threshold),
                    arguments.decision_delay,
                )
            )
        elif arguments.command == "compare-series":
            report = _compare_series(
                arguments.pair,
                arguments.interval,
                _thresholds(arguments.threshold),
                arguments.decision_delay,
            )
        elif arguments.command == "history-series":
            report = _series(arguments)
        else:
            report = _snapshot(arguments)
    except httpx.RequestError:
        print(
            encode_json({"error": "Market-data request failed without a response"}), file=sys.stderr
        )
        return 2
    except (OSError, ValueError, KeyError, TypeError, DecimalException, duckdb.Error) as error:
        print(encode_json({"error": str(error)}), file=sys.stderr)
        return 2
    print(encode_json(report))
    return 130 if report.get("interrupted") else 0


if __name__ == "__main__":
    raise SystemExit(main())
