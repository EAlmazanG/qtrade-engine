import argparse
import os
import sys
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Literal

import duckdb
import httpx
from qtrade_adapters.alpaca import AlpacaError, capture_iex, get_session, history
from qtrade_adapters.equities import MARKET_ZONE, validate_symbols
from qtrade_adapters.massive import historical_sip

from qtrade_research.alpaca_evidence import Snapshot, compare, digest, read_snapshot, write_snapshot
from qtrade_research.backtest import encode_json

INTERVALS: dict[str, Literal[15, 60, "day"]] = {"15m": 15, "1h": 60, "1d": "day"}


def _headers() -> dict[str, str]:
    key = os.environ.get("APCA_API_KEY_ID")
    secret = os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        raise AlpacaError("Set APCA_API_KEY_ID and APCA_API_SECRET_KEY locally")
    return {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}


def _snapshot(arguments: argparse.Namespace) -> dict[str, object]:
    symbols = validate_symbols(arguments.symbols)
    credentials = _headers()
    with httpx.Client(headers=credentials, timeout=15, follow_redirects=False) as client:
        session = get_session(client, arguments.date)
        if arguments.command == "history":
            started = datetime.now(UTC)
            if started < session.closes_at:
                raise AlpacaError("Download historical evidence after the regular session closes")
            if arguments.provider == "massive":
                if arguments.feed != "sip":
                    raise ValueError("Use --feed sip with --provider massive")
                if started.astimezone(MARKET_ZONE).date() <= session.day:
                    raise ValueError(
                        "Massive Basic history is available after midnight New York time"
                    )
                key = os.environ.get("MASSIVE_API_KEY")
                if not key:
                    raise ValueError("Set MASSIVE_API_KEY locally")
                with httpx.Client(
                    headers={"Authorization": "Bearer " + key}, timeout=15, follow_redirects=False
                ) as massive:
                    bars = historical_sip(massive, session, symbols)
            else:
                bars = history(client, session, symbols, arguments.feed)
            snapshot = Snapshot(
                session,
                arguments.feed,
                "history",
                symbols,
                bars,
                started,
                datetime.now(UTC),
                provider=arguments.provider,
            )
        else:
            capture = capture_iex(session, symbols, credentials)
            snapshot = Snapshot(
                session,
                "iex",
                "stream",
                symbols,
                capture.observations,
                capture.started_at,
                capture.ended_at,
                capture.reconnects,
                capture.interrupted,
            )
    identifier = write_snapshot(arguments.output, snapshot)
    return {
        "snapshot_id": identifier,
        "observations": len(snapshot.observations),
        "feed": snapshot.feed,
        "provider": snapshot.provider,
        "origin": snapshot.origin,
        "session": session.day.isoformat(),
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
        print(encode_json({"error": "Alpaca request failed without a response"}), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, DecimalException, duckdb.Error) as error:
        print(encode_json({"error": str(error)}), file=sys.stderr)
        return 2
    print(encode_json(report))
    return 130 if report.get("interrupted") else 0


if __name__ == "__main__":
    raise SystemExit(main())
