import argparse
import sys
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import DecimalException
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile, ZipInfo

from qtrade_adapters.equities import validate_symbols
from qtrade_engine.equity_replay import EquitySession

from qtrade_research.alpaca_evidence import SnapshotFeed, SnapshotProvider
from qtrade_research.bounded_zip import MAX_BUNDLE_BYTES, read_zip_member
from qtrade_research.equity_calendar import parse_series_metadata as parse_series_metadata
from qtrade_research.equity_snapshot import load_equity_evidence

MANIFEST = "series.json"
MAX_MANIFEST_BYTES = 64 * 1024


def _members(days: tuple[date, ...]) -> Iterator[str]:
    return (f"sessions/{day.isoformat()}.zip" for day in days)


def load_equity_series(raw: bytes, symbol: str) -> tuple[EquitySession, ...]:
    return load_equity_series_evidence(raw, symbol)[0]


def load_equity_series_evidence(
    raw: bytes, symbol: str
) -> tuple[tuple[EquitySession, ...], SnapshotProvider, SnapshotFeed]:
    validate_symbols([symbol])
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("The equity series exceeds 16 MiB")
    try:
        with ZipFile(BytesIO(raw)) as archive:
            days, splits, dividends = parse_series_metadata(
                read_zip_member(archive, MANIFEST, MAX_MANIFEST_BYTES), symbol
            )
            names = tuple(_members(days))
            entries = archive.infolist()
            if len(entries) != len(names) + 1 or set(archive.namelist()) != {MANIFEST, *names}:
                raise ValueError("Archive sessions must match the declared market calendar exactly")
            if sum(entry.file_size for entry in entries) > MAX_BUNDLE_BYTES:
                raise ValueError("The expanded equity series exceeds 16 MiB")
            venue: tuple[SnapshotProvider, SnapshotFeed] | None = None
            sessions = []
            for day, name in zip(days, names, strict=True):
                session, provider, feed = load_equity_evidence(
                    read_zip_member(archive, name, MAX_BUNDLE_BYTES), symbol
                )
                if session.day != day:
                    raise ValueError("An archived session disagrees with its declared market date")
                if venue is not None and venue != (provider, feed):
                    raise ValueError("The equity series must use one provider and feed")
                venue = provider, feed
                sessions.append(
                    replace(session, split=splits.get(day), dividends=tuple(dividends.get(day, ())))
                )
            assert venue is not None
            return tuple(sessions), venue[0], venue[1]
    except (BadZipFile, DecimalException, KeyError, NotImplementedError, OSError) as error:
        raise ValueError("The equity series cannot be read") from error


def pack_equity_series(metadata: bytes, directory: Path, symbol: str) -> bytes:
    if len(metadata) > MAX_MANIFEST_BYTES:
        raise ValueError("The equity series metadata exceeds 64 KiB")
    days, _, _ = parse_series_metadata(metadata, symbol)
    members = tuple(_members(days))
    paths = [directory / Path(member).name for member in members]
    if len(metadata) + sum(path.stat().st_size for path in paths) > MAX_BUNDLE_BYTES:
        raise ValueError("The equity series exceeds 16 MiB")
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(ZipInfo(MANIFEST), metadata)
        for member, path in zip(members, paths, strict=True):
            with path.open("rb") as source:
                content = source.read(MAX_BUNDLE_BYTES - output.tell() + 1)
            if output.tell() + len(content) > MAX_BUNDLE_BYTES:
                raise ValueError("The equity series exceeds 16 MiB")
            archive.writestr(ZipInfo(member), content)
    raw = output.getvalue()
    load_equity_series(raw, symbol)
    return raw


def write_series(path: Path, raw: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent) as stage:
        stage.write(raw)
        stage.flush()
        path.hardlink_to(stage.name)


def main() -> int:
    parser = argparse.ArgumentParser(description="Pack historical equity sessions for local replay")
    parser.add_argument("--instrument", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sessions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.manifest.open("rb") as metadata:
            raw = pack_equity_series(
                metadata.read(MAX_MANIFEST_BYTES + 1), args.sessions, args.instrument
            )
        write_series(args.output, raw)
    except (OSError, ValueError, DecimalException) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
