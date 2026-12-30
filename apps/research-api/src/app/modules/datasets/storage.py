import csv
import gzip
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

import duckdb
from qtrade_adapters.kraken import INSTRUMENTS, Dataset, load_hourly
from qtrade_engine.backtest import Candle
from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    EquitySourceFormat,
    load_equity_history,
)
from qtrade_research.bounded_zip import read_zip_member
from qtrade_research.equity_snapshot import MAX_BUNDLE_BYTES
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.modules.datasets.model import (
    AssetRecord,
    DatasetRecord,
    InstrumentRecord,
    SnapshotRecord,
    VenueInstrumentRecord,
)

SCHEMA_VERSION = 1
INTERVAL_MINUTES = 60
AVAILABILITY_POLICY = "assumed_at_bar_close"


def _snapshot_folder(database: Session, dataset_id: str) -> Path:
    url = database.get_bind().engine.url
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise ValueError("Market snapshots require a file-backed research database")
    file = Path(url.database).resolve()
    return file.with_name(f"{file.name}.market") / dataset_id


@contextmanager
def _publish(target: Path) -> Iterator[Path]:
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        staging = Path(handle.name)
    try:
        yield staging
        with staging.open("rb") as stream:
            os.fsync(stream.fileno())
        try:
            os.link(staging, target)
        except FileExistsError:
            pass
        # Include the parent entries for a newly created dataset or version directory.
        for folder in (target.parent, target.parent.parent, target.parent.parent.parent):
            descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    finally:
        staging.unlink(missing_ok=True)


def _checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def open_market_reader() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(config={"threads": "1"})


def _write_candles(path: Path, candles: tuple[Candle, ...]) -> None:
    with (
        NamedTemporaryFile(mode="w+", newline="", encoding="utf-8", dir=path.parent) as rows,
        open_market_reader() as query,
    ):
        csv.writer(rows).writerows(
            (
                candle.opened_at.replace(tzinfo=None).isoformat(),
                candle.closed_at.replace(tzinfo=None).isoformat(),
                candle.opening,
                candle.high,
                candle.low,
                candle.closing,
                candle.volume,
            )
            for candle in candles
        )
        rows.flush()
        query.read_csv(
            rows.name,
            columns={
                "opened_at": "TIMESTAMP",
                "closed_at": "TIMESTAMP",
                "open": "VARCHAR",
                "high": "VARCHAR",
                "low": "VARCHAR",
                "close": "VARCHAR",
                "volume": "VARCHAR",
            },
            auto_detect=False,
            header=False,
            delimiter=",",
        ).project("*, closed_at AS available_at").order("opened_at").write_parquet(
            str(path), compression="zstd", row_group_size=16384
        )


def _read_candles(
    path: Path, reader: duckdb.DuckDBPyConnection | None = None
) -> tuple[Candle, ...]:
    with open_market_reader() if reader is None else nullcontext(reader) as query:
        cursor = query.execute(
            """
            SELECT opened_at, closed_at, open, high, low, close, volume
            FROM read_parquet(?) ORDER BY opened_at
            """,
            [str(path)],
        )
        candles: list[Candle] = []
        while rows := cursor.fetchmany(8192):
            candles.extend(
                Candle(
                    opened.replace(tzinfo=UTC), closed.replace(tzinfo=UTC), *map(Decimal, prices)
                )
                for opened, closed, *prices in rows
            )
    return tuple(candles)


def venue_instrument_id(instrument: str) -> str:
    return f"kraken:spot:{instrument}"


def register_instrument(database: Session, instrument: str) -> None:
    base, quote = instrument.split("/")
    instrument_id = f"spot:{instrument}"
    database.execute(
        insert(AssetRecord).values([{"code": base}, {"code": quote}]).on_conflict_do_nothing()
    )
    database.execute(
        insert(InstrumentRecord)
        .values(id=instrument_id, base_asset=base, quote_asset=quote, kind="spot")
        .on_conflict_do_nothing()
    )
    database.execute(
        insert(VenueInstrumentRecord)
        .values(
            id=venue_instrument_id(instrument),
            instrument_id=instrument_id,
            venue="kraken",
            symbol=INSTRUMENTS[instrument].symbol,
        )
        .on_conflict_do_nothing()
    )


def publish_snapshot(
    database: Session, dataset_id: str, instrument: str, raw: bytes, candles: Dataset
) -> SnapshotRecord:
    folder = _snapshot_folder(database, dataset_id)
    original = folder / "source.gz"
    if not original.exists():
        with _publish(original) as staging:
            staging.write_bytes(gzip.compress(raw, mtime=0))
    with gzip.open(original, "rb") as stream:
        if file_digest(stream, "sha256").digest() != sha256(raw).digest():
            raise ValueError("Archived market source does not match its identity")

    parquet = folder / f"v{SCHEMA_VERSION}" / "candles.parquet"
    if not parquet.exists():
        with _publish(parquet) as staging:
            _write_candles(staging, candles.candles)
    if _read_candles(parquet) != candles.candles:
        raise ValueError("Market snapshot does not match its source")

    return SnapshotRecord(
        dataset_id=dataset_id,
        venue_instrument_id=venue_instrument_id(instrument),
        schema_version=SCHEMA_VERSION,
        parquet_sha256=_checksum(parquet),
        interval_minutes=INTERVAL_MINUTES,
        availability_policy=AVAILABILITY_POLICY,
        skipped_open_candles=candles.skipped_open_candles,
    )


def publish_equity_bundle(database: Session, dataset_id: str, raw: bytes) -> None:
    target = _snapshot_folder(database, dataset_id) / "session.zip"
    if not target.exists():
        with _publish(target) as staging:
            staging.write_bytes(raw)
    if _checksum(target) != sha256(raw).hexdigest():
        raise ValueError("Archived equity session does not match its identity")


def read_equity_bundle(database: Session, source: DatasetRecord) -> bytes:
    return _verified_bundle(_snapshot_folder(database, source.id) / "session.zip", source.sha256)


def _verified_bundle(target: Path, expected: str) -> bytes:
    try:
        with target.open("rb") as stream:
            raw = stream.read(MAX_BUNDLE_BYTES + 1)
    except OSError as error:
        raise ValueError("Archived equity session is unreadable") from error
    if len(raw) > MAX_BUNDLE_BYTES or sha256(raw).hexdigest() != expected:
        raise ValueError("Archived equity session does not match its identity")
    return raw


def _snapshot_path(database: Session, snapshot: SnapshotRecord) -> Path:
    if (
        snapshot.schema_version != SCHEMA_VERSION
        or snapshot.interval_minutes != INTERVAL_MINUTES
        or snapshot.availability_policy != AVAILABILITY_POLICY
    ):
        raise ValueError("Unsupported market snapshot")
    return (
        _snapshot_folder(database, snapshot.dataset_id)
        / f"v{snapshot.schema_version}/candles.parquet"
    )


@lru_cache(maxsize=256)
def _equity_reference(
    path: Path, expected: str, instrument: str, fmt: EquitySourceFormat
) -> Decimal:
    history = load_equity_history(_verified_bundle(path, expected), instrument, fmt)
    return history[0].candles[0].closing


@lru_cache(maxsize=256)
def _hourly_reference(path: Path, expected: str) -> Decimal:
    try:
        if _checksum(path) != expected:
            raise ValueError("Market snapshot checksum mismatch")
        with open_market_reader() as query:
            row = query.execute(
                "SELECT close FROM read_parquet(?) ORDER BY opened_at LIMIT 1", [str(path)]
            ).fetchone()
    except (OSError, duckdb.Error) as error:
        raise ValueError("Market snapshot is unreadable") from error
    if row is None:
        raise ValueError("Empty market snapshot")
    return Decimal(row[0])


def first_close(database: Session, source: DatasetRecord) -> Decimal:
    fmt = source.replay_format
    if fmt == EQUITY_FORMAT or fmt == EQUITY_SERIES_FORMAT or fmt == EQUITY_DAILY_FORMAT:
        path = _snapshot_folder(database, source.id) / "session.zip"
        return _equity_reference(path, source.sha256, source.instrument, fmt)
    snapshot = database.get(SnapshotRecord, source.id)
    if snapshot is None:
        return read_dataset(database, source).candles[0].closing
    return _hourly_reference(_snapshot_path(database, snapshot), snapshot.parquet_sha256)


def read_dataset(
    database: Session, source: DatasetRecord, reader: duckdb.DuckDBPyConnection | None = None
) -> Dataset:
    if (
        source.replay_format == EQUITY_FORMAT
        or source.replay_format == EQUITY_SERIES_FORMAT
        or source.replay_format == EQUITY_DAILY_FORMAT
    ):
        raise ValueError("Use the equity replay path for this dataset")
    snapshot = database.get(SnapshotRecord, source.id)
    if snapshot is None:
        raw = source.payload
        if raw is None or sha256(raw).hexdigest() != source.sha256:
            raise ValueError("Legacy market source does not match its identity")
        return load_hourly(raw, source.instrument, source.replay_format)

    path = _snapshot_path(database, snapshot)
    try:
        if _checksum(path) != snapshot.parquet_sha256:
            raise ValueError("Market snapshot checksum mismatch")
        candles = _read_candles(path, reader)
    except (OSError, duckdb.Error) as error:
        raise ValueError("Market snapshot is unreadable") from error
    if (
        not candles
        or len(candles) != source.candle_count
        or candles[0].opened_at != datetime.fromisoformat(source.first_opened_at)
        or candles[-1].closed_at != datetime.fromisoformat(source.last_closed_at)
    ):
        raise ValueError("Market snapshot does not match its manifest")
    return Dataset(candles, snapshot.skipped_open_candles)


def read_hourly_source(database: Session, source: DatasetRecord) -> bytes:
    raw = source.payload
    if raw is None:
        with gzip.open(_snapshot_folder(database, source.id) / "source.gz", "rb") as stream:
            raw = stream.read(MAX_BUNDLE_BYTES + 1)
    if sha256(raw).hexdigest() != source.sha256:
        raise ValueError("Invalid source checksum")
    return raw


@lru_cache(maxsize=2048)
def _archive_kind(path: Path, symbol: str) -> str:
    with ZipFile(path) as archive:
        metadata = json.loads(read_zip_member(archive, "metadata.json", 4096))
    if metadata.get("symbol") != symbol or metadata.get("format") not in (
        "pattern-daily",
        "pattern-minute",
    ):
        return "unknown"
    return {"INDEX": "index", "ETF": "etf", "EQUITY": "stock"}.get(
        str(metadata.get("kind")), "unknown"
    )


def daily_asset_types(database: Session, symbols: set[str]) -> dict[str, str]:
    if not symbols:
        return {}
    rows = database.execute(
        select(DatasetRecord.id, DatasetRecord.instrument)
        .where(
            DatasetRecord.source_format.in_(("pattern-daily", "pattern-minute")),
            DatasetRecord.instrument.in_(symbols),
        )
        .order_by(DatasetRecord.last_closed_at, DatasetRecord.id)
    )
    kinds: dict[str, str] = {}
    for key, symbol in rows:
        try:
            kind = _archive_kind(_snapshot_folder(database, key) / "session.zip", symbol)
        except (OSError, BadZipFile, ValueError, KeyError):
            continue
        if kind != "unknown":
            kinds[symbol] = kind
    return kinds


type Prices = tuple[Decimal, Decimal, Decimal, Decimal]


def hourly_prices(
    database: Session, source: DatasetRecord, start: int, stop: int
) -> Iterator[Prices]:
    snapshot = database.get(SnapshotRecord, source.id)
    if snapshot is None:
        candles = read_dataset(database, source).candles
        if len(candles) != source.candle_count:
            raise ValueError("Bar count changed")
        for bar in candles[start:stop]:
            yield bar.opening, bar.high, bar.low, bar.closing
        return

    path = _snapshot_path(database, snapshot)
    first = datetime.fromisoformat(source.first_opened_at).astimezone(UTC).replace(tzinfo=None)
    last = datetime.fromisoformat(source.last_closed_at).astimezone(UTC).replace(tzinfo=None)
    try:
        if _checksum(path) != snapshot.parquet_sha256:
            raise ValueError("Market snapshot checksum mismatch")
        with open_market_reader() as query:
            bounds = query.execute(
                "SELECT count(*), min(opened_at), max(closed_at) FROM read_parquet(?)",
                [str(path)],
            ).fetchone()
            if bounds != (source.candle_count, first, last):
                raise ValueError("Market snapshot does not match its manifest")
            cursor = query.execute(
                """
                SELECT open, high, low, close FROM read_parquet(?)
                WHERE opened_at >= ? AND opened_at < ? ORDER BY opened_at
                """,
                [str(path), first + timedelta(hours=start), first + timedelta(hours=stop)],
            )
            count = 0
            while rows := cursor.fetchmany(8192):
                count += len(rows)
                for opening, high, low, closing in rows:
                    yield Decimal(opening), Decimal(high), Decimal(low), Decimal(closing)
            if count != stop - start:
                raise ValueError("Incomplete market window")
    except (OSError, duckdb.Error) as error:
        raise ValueError("Market snapshot is unreadable") from error


def discard_files(db: Session, key: str) -> None:
    folder = _snapshot_folder(db, key)
    if folder.is_symlink() or folder.parent.is_symlink():
        raise OSError("Untrusted market folder")
    for path in (folder / "session.zip", folder / "source.gz"):
        path.unlink(missing_ok=True)
    for version in folder.glob("v[0-9]*"):
        if version.name[1:].isdigit() and not version.is_symlink():
            (version / "candles.parquet").unlink(missing_ok=True)
            version.rmdir()
    if folder.exists():
        folder.rmdir()
