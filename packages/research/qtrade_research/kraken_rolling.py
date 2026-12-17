import argparse
import sys
from collections.abc import Sequence
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from qtrade_adapters.kraken import INSTRUMENTS, closed_rest_history
from qtrade_engine.backtest import Candle

from qtrade_research.backtest import encode_json

MAX_SNAPSHOT_BYTES = 1024 * 1024
MAX_SNAPSHOTS = 128


def merge_snapshots(snapshots: Sequence[bytes], instrument: str) -> tuple[bytes, dict[str, object]]:
    if instrument not in INSTRUMENTS:
        raise ValueError("Select a supported Kraken instrument")
    if not 2 <= len(snapshots) <= MAX_SNAPSHOTS:
        raise ValueError("Provide between two and 128 Kraken REST snapshots")
    sources = []
    for raw in snapshots:
        if len(raw) > MAX_SNAPSHOT_BYTES:
            raise ValueError("A Kraken REST snapshot exceeds 1 MiB")
        observations = closed_rest_history(raw, instrument)
        source = {
            "sha256": sha256(raw).hexdigest(),
            "first_opened_at": observations[0][0].opened_at.isoformat(),
            "last_closed_at": observations[-1][0].closed_at.isoformat(),
            "bar_count": len(observations),
        }
        sources.append((source, observations))
    sources.sort(key=lambda entry: (entry[0]["first_opened_at"], entry[0]["sha256"]))

    merged: dict[datetime, tuple[Candle, int]] = {}
    last_closed_at = sources[0][1][0][0].opened_at
    for _, observations in sources:
        if merged and observations[0][0].opened_at >= last_closed_at:
            raise ValueError("Successive REST snapshots require at least one shared closed hour")
        for candle, count in observations:
            stamp = candle.opened_at
            record = candle, count
            if stamp in merged and merged[stamp] != record:
                raise ValueError(f"Closed OHLCVT conflict at {stamp.isoformat()}")
            merged[stamp] = record
        last_closed_at = max(last_closed_at, observations[-1][0].closed_at)

    first_opened_at = sources[0][1][0][0].opened_at
    data = "".join(
        ",".join(
            (
                str(int(candle.opened_at.timestamp())),
                str(candle.opening),
                str(candle.high),
                str(candle.low),
                str(candle.closing),
                str(candle.volume),
                str(count),
            )
        )
        + "\n"
        for candle, count in merged.values()
    ).encode()
    member = f"{INSTRUMENTS[instrument].symbol}_60.csv"
    manifest: dict[str, object] = {
        "schema_version": 1,
        "provider": "kraken",
        "origin": "merged-spot-rest-ohlc",
        "source_format": "kraken-ohlcvt",
        "instrument": instrument,
        "member": member,
        "sha256": sha256(data).hexdigest(),
        "first_opened_at": first_opened_at,
        "last_closed_at": last_closed_at,
        "bar_count": len(merged),
        "repeated_closed_rows": sum(len(rows) for _, rows in sources) - len(merged),
        "snapshots": [source for source, _ in sources],
    }
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(ZipInfo(member), data, compress_type=ZIP_DEFLATED)
        archive.writestr(ZipInfo("manifest.json"), encode_json(manifest) + "\n")
    return output.getvalue(), manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extend local Kraken history with overlapping REST snapshots"
    )
    parser.add_argument("--instrument", required=True, choices=INSTRUMENTS)
    parser.add_argument("--snapshot", action="append", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if not 2 <= len(args.snapshot) <= MAX_SNAPSHOTS:
            raise ValueError("Provide between two and 128 Kraken REST snapshots")
        snapshots = []
        for path in args.snapshot:
            with path.open("rb") as source:
                snapshots.append(source.read(MAX_SNAPSHOT_BYTES + 1))
        bundle, manifest = merge_snapshots(snapshots, args.instrument)
        with NamedTemporaryFile(dir=args.output.parent) as stage:
            stage.write(bundle)
            stage.flush()
            args.output.hardlink_to(stage.name)
    except (OSError, ValueError, OverflowError) as error:
        print(
            encode_json({"code": "invalid_kraken_snapshot_series", "error": str(error)}),
            file=sys.stderr,
        )
        return 2
    print(encode_json(manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
