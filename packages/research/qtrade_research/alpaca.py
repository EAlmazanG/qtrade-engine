import argparse
import sys
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Literal

import duckdb
import httpx
from qtrade_adapters.alpaca import AlpacaError, capture_iex, get_session, history
from qtrade_adapters.equities import MARKET_ZONE, Feed, validate_symbols
from qtrade_adapters.massive import historical_sip

from qtrade_research.alpaca_evidence import (
    Provider,
    Snapshot,
    compare,
    digest,
    read_snapshot,
    write_snapshot,
)
from qtrade_research.backtest import encode_json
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
        if started < session.closes_at:
            raise AlpacaError("Download historical evidence after the regular session closes")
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


def _compare(arguments: argparse.Namespace) -> dict[str, object]:
    candidate = read_snapshot(arguments.iex)
    reference = read_snapshot(arguments.sip)
    thresholds: dict[str, Decimal] = {}
    for value in arguments.threshold:
        symbol, separator, amount = value.partition("=")
        if not separator or symbol in thresholds:
            raise ValueError("Use one --threshold SYMBOL=PRICE per instrument")
        thresholds[symbol] = Decimal(amount)
    return {
        "schema_version": 1,
        "session": candidate.session.day.isoformat(),
        "iex_snapshot_id": digest(arguments.iex / "manifest.json"),
        "sip_snapshot_id": digest(arguments.sip / "manifest.json"),
        "iex_origin": candidate.origin,
        "sip_provider": reference.provider,
        "iex_reconnects": candidate.reconnects,
        "iex_started_at": candidate.started_at,
        "iex_ended_at": candidate.ended_at,
        "iex_interrupted": candidate.interrupted,
        "interval": arguments.interval,
        "decision_delay_seconds": arguments.decision_delay,
        "results": compare(
            candidate,
            reference,
            INTERVALS[arguments.interval],
            thresholds,
            arguments.decision_delay,
        ),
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
    comparison = commands.add_parser("compare", help="Compare IEX with a historical SIP snapshot")
    comparison.add_argument("--iex", type=Path, required=True)
    comparison.add_argument("--sip", type=Path, required=True)
    comparison.add_argument("--interval", choices=INTERVALS, required=True)
    comparison.add_argument("--threshold", action="append", required=True)
    comparison.add_argument("--decision-delay", type=int, default=5)

    arguments = parser.parse_args()
    try:
        report = _compare(arguments) if arguments.command == "compare" else _snapshot(arguments)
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
