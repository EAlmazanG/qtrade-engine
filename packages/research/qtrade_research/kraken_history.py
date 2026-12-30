import argparse
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from qtrade_adapters.kraken import HOUR, INSTRUMENTS, read_archive_interval

from qtrade_research.backtest import encode_json


def _hour(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Use timestamps with an explicit UTC offset")
    utc = value.astimezone(UTC)
    if utc != utc.replace(minute=0, second=0, microsecond=0):
        raise ValueError("Use UTC hour boundaries")
    return utc


def history_interval(
    start: datetime, end: datetime, minimum_bars: int
) -> tuple[datetime, datetime]:
    start, end = _hour(start), _hour(end)
    if start >= end or minimum_bars < 1:
        raise ValueError("Require a positive interval and minimum bar count")
    return start, end


def continuous_runs(times: list[datetime]) -> Iterator[list[datetime]]:
    first = 0
    for index, (left, right) in enumerate(pairwise(times), 1):
        if right - left != HOUR:
            yield times[first:index]
            first = index
    if times:
        yield times[first:]


def partition_history(
    sources: dict[str, bytes],
    start: datetime,
    end: datetime,
    minimum_bars: int,
    archive: ZipFile,
) -> dict[str, object]:
    start, end = history_interval(start, end, minimum_bars)
    if not sources or not sources.keys() <= INSTRUMENTS.keys():
        raise ValueError("Select one or more supported Kraken instruments")
    expected = (end - start) // HOUR
    rows = {
        instrument: read_archive_interval(raw, start, end)
        for instrument, raw in sorted(sources.items())
    }
    common = sorted(set.intersection(*(set(series) for series in rows.values())))
    segments: list[dict[str, object]] = []
    for timestamps in continuous_runs(common):
        opened_at, closed_at = timestamps[0], timestamps[-1] + HOUR
        files = []
        block = opened_at.strftime("%Y%m%dT%H%MZ")
        if len(timestamps) >= minimum_bars:
            for instrument, series in rows.items():
                filename = f"{block}/{INSTRUMENTS[instrument].symbol}_60.csv"
                raw = ("\n".join(series[stamp] for stamp in timestamps) + "\n").encode()
                archive.writestr(ZipInfo(filename), raw, compress_type=ZIP_DEFLATED)
                files.append(
                    {
                        "instrument": instrument,
                        "member": filename,
                        "sha256": sha256(raw).hexdigest(),
                    }
                )
        segments.append(
            {
                "first_opened_at": opened_at,
                "last_closed_at": closed_at,
                "bar_count": len(timestamps),
                "files": files,
            }
        )
    manifest = {
        "schema_version": 1,
        "source_format": "kraken-ohlcvt",
        "start": start,
        "end": end,
        "minimum_bars": minimum_bars,
        "missing_common_hours": expected - len(common),
        "sources": [
            {
                "instrument": instrument,
                "sha256": sha256(sources[instrument]).hexdigest(),
                "missing_hours": expected - len(series),
            }
            for instrument, series in rows.items()
        ],
        "segments": segments,
    }
    archive.writestr(ZipInfo("manifest.json"), encode_json(manifest) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Partition local Kraken archives by hourly gaps")
    parser.add_argument(
        "--series", action="append", nargs=2, required=True, metavar=("PAIR", "CSV")
    )
    parser.add_argument("--start", required=True, type=datetime.fromisoformat)
    parser.add_argument("--end", required=True, type=datetime.fromisoformat)
    parser.add_argument("--minimum-bars", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        source_paths = dict(args.series)
        if len(source_paths) != len(args.series) or not source_paths.keys() <= INSTRUMENTS.keys():
            raise ValueError("Provide one archive per supported instrument")
        sources = {instrument: Path(path).read_bytes() for instrument, path in source_paths.items()}
        with NamedTemporaryFile(dir=args.output.parent) as stage:
            with ZipFile(stage, "w") as archive:
                manifest = partition_history(
                    sources, args.start, args.end, args.minimum_bars, archive
                )
            stage.flush()
            args.output.hardlink_to(stage.name)
    except (ValueError, OSError) as error:
        print(encode_json({"code": "invalid_kraken_history", "error": str(error)}), file=sys.stderr)
        return 2
    print(encode_json(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
