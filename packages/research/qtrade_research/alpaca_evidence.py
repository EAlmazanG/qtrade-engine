import csv
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict

import duckdb
from qtrade_adapters.equities import (
    MINUTE,
    Feed,
    Observation,
    Session,
    parse_timestamp,
    validate_symbols,
)
from qtrade_engine.backtest import Candle, CloseThreshold

Origin = Literal["history", "stream"]
Provider = Literal["alpaca", "massive"]
SnapshotProvider = Literal[Provider, "quantconnect"]
SnapshotFeed = Literal[Feed, "lean-us-equity"]
COLUMNS = {
    "sequence": "INTEGER",
    "symbol": "VARCHAR",
    "opened_at": "TIMESTAMP",
    "open": "VARCHAR",
    "high": "VARCHAR",
    "low": "VARCHAR",
    "close": "VARCHAR",
    "volume": "VARCHAR",
    "received_at": "TIMESTAMP",
}


@dataclass(frozen=True)
class Snapshot:
    session: Session
    feed: SnapshotFeed
    origin: Origin
    symbols: tuple[str, ...]
    observations: tuple[Observation, ...]
    started_at: datetime
    ended_at: datetime
    reconnects: int = 0
    interrupted: bool = False
    provider: SnapshotProvider = "alpaca"
    source_sha256: str | None = None

    def __post_init__(self) -> None:
        if (
            self.started_at.utcoffset() != timedelta(0)
            or self.ended_at.utcoffset() != timedelta(0)
            or self.started_at > self.ended_at
            or self.reconnects < 0
            or self.provider not in ("alpaca", "massive", "quantconnect")
            or self.feed not in ("iex", "sip", "lean-us-equity")
            or self.origin not in ("history", "stream")
            or tuple(self.symbols) != validate_symbols(list(self.symbols))
        ):
            raise ValueError("Invalid equity snapshot metadata")
        if self.provider == "quantconnect":
            if (
                (self.feed, self.origin) != ("lean-us-equity", "history")
                or not self.source_sha256
                or not re.fullmatch(r"[a-f0-9]{64}", self.source_sha256)
            ):
                raise ValueError("LEAN history requires its original archive digest")
        elif self.feed == "lean-us-equity" or self.source_sha256 is not None:
            raise ValueError("LEAN provenance requires a QuantConnect historical snapshot")
        if self.provider == "massive" and (self.feed, self.origin) != ("sip", "history"):
            raise ValueError("Massive is supported only as a historical SIP reference")
        if self.origin == "stream" and self.feed != "iex":
            raise ValueError("Only IEX streaming is supported")
        if self.origin == "history" and (self.interrupted or self.reconnects):
            raise ValueError("History snapshots must be complete downloads")

        seen: set[tuple[str, datetime]] = set()
        for observation in self.observations:
            candle = observation.candle
            received = observation.received_at
            key = observation.symbol, candle.opened_at
            if (
                (received is None and key in seen)
                or observation.symbol not in self.symbols
                or candle.closed_at - candle.opened_at != MINUTE
                or candle.opened_at.utcoffset() != timedelta(0)
                or candle.opened_at.second
                or candle.opened_at.microsecond
                or not self.session.contains(candle)
                or (self.origin == "history") != (received is None)
                or (received is not None and not self.started_at <= received <= self.ended_at)
            ):
                raise ValueError("Invalid or duplicate observation in Alpaca snapshot")
            seen.add(key)


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def write_snapshot(output: Path, snapshot: Snapshot) -> str:
    if output.exists():
        raise ValueError("Choose a new output directory for an immutable snapshot")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "snapshot"
        stage.mkdir(mode=0o700)
        parquet = stage / "bars.parquet"
        scratch = Path(temporary) / "bars.csv"
        with scratch.open("w", newline="", encoding="utf-8") as target:
            csv.writer(target).writerows(
                (
                    sequence,
                    row.symbol,
                    row.candle.opened_at.replace(tzinfo=None).isoformat(),
                    row.candle.opening,
                    row.candle.high,
                    row.candle.low,
                    row.candle.closing,
                    row.candle.volume,
                    row.received_at.replace(tzinfo=None).isoformat() if row.received_at else None,
                )
                for sequence, row in enumerate(snapshot.observations)
            )
        with duckdb.connect(config={"threads": "1"}) as database:
            if snapshot.observations:
                data = database.read_csv(
                    str(scratch), columns=COLUMNS, header=False, auto_detect=False, delimiter=","
                )
            else:
                database.execute(
                    "CREATE TABLE bars ("
                    + ", ".join(f"{name} {kind}" for name, kind in COLUMNS.items())
                    + ")"
                )
                data = database.table("bars")
            data.order("sequence").write_parquet(str(parquet), compression="zstd")

        metadata = {
            "schema_version": 1,
            "provider": snapshot.provider,
            "interval_minutes": 1,
            "currency": "USD",
            "adjustment": "raw",
            "feed": snapshot.feed,
            "origin": snapshot.origin,
            "symbols": snapshot.symbols,
            "session": snapshot.session.day.isoformat(),
            "opens_at": snapshot.session.opens_at.isoformat(),
            "closes_at": snapshot.session.closes_at.isoformat(),
            "started_at": snapshot.started_at.isoformat(),
            "ended_at": snapshot.ended_at.isoformat(),
            "reconnects": snapshot.reconnects,
            "interrupted": snapshot.interrupted,
            "observation_count": len(snapshot.observations),
            "parquet_sha256": digest(parquet),
        }
        if snapshot.source_sha256 is not None:
            metadata["source_sha256"] = snapshot.source_sha256
        manifest = stage / "manifest.json"
        manifest.write_text(json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        identifier = digest(manifest)
        stage.rename(output)
        return identifier


def read_snapshot(folder: Path, *, max_observations: int | None = None) -> Snapshot:
    metadata = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    parquet = folder / "bars.parquet"
    if (
        not isinstance(metadata, dict)
        or metadata.get("schema_version") != 1
        or metadata.get("provider") not in ("alpaca", "massive", "quantconnect")
        or metadata.get("interval_minutes") != 1
        or metadata.get("currency") != "USD"
        or metadata.get("adjustment") != "raw"
        or not isinstance(metadata.get("symbols"), list)
        or any(not isinstance(symbol, str) for symbol in metadata["symbols"])
        or type(metadata.get("reconnects")) is not int
        or type(metadata.get("interrupted")) is not bool
        or type(metadata.get("observation_count")) is not int
        or (
            metadata.get("source_sha256") is not None
            and not isinstance(metadata["source_sha256"], str)
        )
        or (
            max_observations is not None
            and not 0 <= metadata["observation_count"] <= max_observations
        )
        or digest(parquet) != metadata.get("parquet_sha256")
    ):
        raise ValueError("Invalid equity snapshot manifest or checksum")
    with duckdb.connect(config={"threads": "1"}) as database:
        observations = (
            database.read_parquet(str(parquet))
            .project(", ".join(f'"{name}"' for name in COLUMNS))
            .order("sequence")
        )
        if max_observations is not None:
            observations = observations.limit(max_observations + 1)
        rows = observations.fetchall()
    if len(rows) != metadata.get("observation_count"):
        raise ValueError("Equity snapshot row count differs from its manifest")
    decoded = []
    for _, symbol, timestamp, opening, high, low, closing, volume, receipt in rows:
        if not isinstance(timestamp, datetime) or (
            receipt is not None and not isinstance(receipt, datetime)
        ):
            raise ValueError("Invalid snapshot timestamp columns")
        opened = timestamp.replace(tzinfo=UTC)
        decoded.append(
            Observation(
                symbol,
                Candle(
                    opened, opened + MINUTE, *map(Decimal, (opening, high, low, closing, volume))
                ),
                receipt.replace(tzinfo=UTC) if receipt is not None else None,
            )
        )
    return Snapshot(
        Session(
            date.fromisoformat(metadata["session"]),
            parse_timestamp(metadata["opens_at"]),
            parse_timestamp(metadata["closes_at"]),
        ),
        metadata["feed"],
        metadata["origin"],
        tuple(metadata["symbols"]),
        tuple(decoded),
        parse_timestamp(metadata["started_at"]),
        parse_timestamp(metadata["ended_at"]),
        metadata["reconnects"],
        metadata["interrupted"],
        metadata["provider"],
        metadata.get("source_sha256"),
    )


def _group(snapshot: Snapshot, symbol: str) -> dict[datetime, list[Observation]]:
    bars: dict[datetime, list[Observation]] = {}
    for row in snapshot.observations:
        if row.symbol == symbol:
            bars.setdefault(row.candle.opened_at, []).append(row)
    for revisions in bars.values():
        revisions.sort(key=lambda row: row.received_at or row.candle.closed_at)
    return bars


def _window(
    minutes: list[datetime],
    observations: dict[datetime, list[Observation]],
    decision_at: datetime,
) -> tuple[int, Candle | None]:
    count = 0
    last = None
    for timestamp in minutes:
        for revision in reversed(observations.get(timestamp, [])):
            if revision.received_at is None or revision.received_at <= decision_at:
                count += 1
                last = revision.candle
                break
    return count, last if last is not None and last.opened_at == minutes[-1] else None


class SymbolComparison(TypedDict):
    symbol: str
    threshold_usd: Decimal
    expected_minutes: int
    iex_missing_minutes: list[datetime]
    sip_missing_minutes: list[datetime]
    iex_revisions: int
    comparable_windows: int
    signal_disagreements: int
    windows: list[dict[str, object]]


def compare(
    candidate: Snapshot,
    reference: Snapshot,
    interval: Literal[15, 60, "day"],
    thresholds: Mapping[str, Decimal],
    decision_delay_seconds: int,
) -> list[SymbolComparison]:
    if (
        candidate.feed != "iex"
        or reference.feed != "sip"
        or reference.origin != "history"
        or candidate.session != reference.session
        or candidate.symbols != reference.symbols
    ):
        raise ValueError("Use matching IEX and historical SIP snapshots from the same session")
    if not 0 <= decision_delay_seconds < 60:
        raise ValueError("Decision delay must be between zero and 59 seconds")
    if set(thresholds) != set(candidate.symbols):
        raise ValueError("Specify one illustrative USD threshold per symbol")
    session = candidate.session
    session_bars = (session.closes_at - session.opens_at) // MINUTE
    minutes = [session.opens_at + index * MINUTE for index in range(session_bars)]
    size = session_bars if interval == "day" else interval
    report: list[SymbolComparison] = []
    for symbol in candidate.symbols:
        strategy = CloseThreshold(thresholds[symbol])
        iex = _group(candidate, symbol)
        sip = _group(reference, symbol)
        windows = []
        for offset in range(0, session_bars, size):
            segment = minutes[offset : offset + size]
            opens, closes = segment[0], segment[-1] + MINUTE
            decision_at = closes + timedelta(seconds=decision_delay_seconds)
            iex_count, iex_bar = _window(segment, iex, decision_at)
            sip_count, sip_bar = _window(segment, sip, decision_at)
            iex_close = iex_bar.closing if iex_bar else None
            sip_close = sip_bar.closing if sip_bar else None
            iex_target = strategy.target_position(iex_bar) if iex_bar else None
            sip_target = strategy.target_position(sip_bar) if sip_bar else None
            windows.append(
                {
                    "opens_at": opens,
                    "closes_at": closes,
                    "decision_at": decision_at,
                    "expected_minutes": len(segment),
                    "iex": {
                        "observed_minutes": iex_count,
                        "close": iex_close,
                        "target": iex_target,
                    },
                    "sip": {
                        "observed_minutes": sip_count,
                        "close": sip_close,
                        "target": sip_target,
                    },
                    "close_difference_usd": (
                        None if iex_close is None or sip_close is None else iex_close - sip_close
                    ),
                    "target_agrees": (
                        None
                        if iex_target is None or sip_target is None
                        else iex_target == sip_target
                    ),
                }
            )
        report.append(
            {
                "symbol": symbol,
                "threshold_usd": strategy.threshold,
                "expected_minutes": session_bars,
                "iex_missing_minutes": [minute for minute in minutes if minute not in iex],
                "sip_missing_minutes": [minute for minute in minutes if minute not in sip],
                "iex_revisions": sum(len(revisions) - 1 for revisions in iex.values()),
                "comparable_windows": sum(
                    window["target_agrees"] is not None for window in windows
                ),
                "signal_disagreements": sum(window["target_agrees"] is False for window in windows),
                "windows": windows,
            }
        )
    return report
