from datetime import timedelta
from decimal import DecimalException
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import duckdb
from qtrade_adapters.equities import MINUTE, validate_symbols
from qtrade_engine.equity_replay import EquitySession

from qtrade_research.alpaca_evidence import SnapshotFeed, SnapshotProvider, read_snapshot

MAX_BUNDLE_BYTES = 16 * 1024 * 1024
MEMBERS = {"manifest.json": 64 * 1024, "bars.parquet": MAX_BUNDLE_BYTES}


def load_equity_session(raw: bytes, symbol: str) -> EquitySession:
    return load_equity_evidence(raw, symbol)[0]


def load_equity_evidence(
    raw: bytes, symbol: str
) -> tuple[EquitySession, SnapshotProvider, SnapshotFeed]:
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("The equity session bundle exceeds 16 MiB")
    validate_symbols([symbol])
    try:
        with ZipFile(BytesIO(raw)) as archive, TemporaryDirectory() as temporary:
            entries = archive.infolist()
            if len(entries) != len(MEMBERS) or set(archive.namelist()) != MEMBERS.keys():
                raise ValueError("Expected manifest.json and bars.parquet in the session bundle")
            folder = Path(temporary)
            for entry in entries:
                (folder / entry.filename).write_bytes(
                    read_zip_member(archive, entry.filename, MEMBERS[entry.filename])
                )
            snapshot = read_snapshot(folder, max_observations=8 * 60 * 30)
    except (
        BadZipFile,
        DecimalException,
        KeyError,
        NotImplementedError,
        TypeError,
        OSError,
        duckdb.Error,
    ) as error:
        raise ValueError("The equity session bundle cannot be read") from error

    if snapshot.origin != "history":
        raise ValueError("Use a historical session bundle for equity replay")
    if symbol not in snapshot.symbols:
        raise ValueError("The selected symbol is missing from this equity session")
    candles = tuple(
        sorted(
            (row.candle for row in snapshot.observations if row.symbol == symbol),
            key=lambda candle: candle.opened_at,
        )
    )
    session = snapshot.session
    duration = session.closes_at - session.opens_at
    if (
        duration > timedelta(hours=8)
        or len(candles) != duration // MINUTE
        or any(
            candle.opened_at != session.opens_at + index * MINUTE
            for index, candle in enumerate(candles)
        )
    ):
        raise ValueError("Equity replay requires complete minute coverage for the regular session")
    return EquitySession(session.day, candles), snapshot.provider, snapshot.feed


def read_zip_member(archive: ZipFile, name: str, limit: int) -> bytes:
    entry = archive.getinfo(name)
    if entry.file_size > limit or entry.flag_bits & 1:
        raise ValueError("The session bundle contains an oversized or encrypted entry")
    with archive.open(entry) as member:
        content = member.read(limit + 1)
    if len(content) != entry.file_size or len(content) > limit:
        raise ValueError("The session archive entry size is invalid")
    return content
