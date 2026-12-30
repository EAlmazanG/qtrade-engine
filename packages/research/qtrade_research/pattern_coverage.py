"""Measure matched sample availability without ranking signals or computing returns."""

import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Final

from qtrade_adapters.kraken import INSTRUMENTS, load_hourly, read_archive_interval
from qtrade_engine.pattern_context import SESSION_EVENTS
from qtrade_engine.scanner import EVENTS

from qtrade_research.backtest import encode_json
from qtrade_research.kraken_history import continuous_runs, history_interval
from qtrade_research.pattern_lab import MIN_PAIRS, Sample, minimum_blocks, native_block
from qtrade_research.pattern_robustness import DEFAULT_SCAN, frame_limits, match, scan_frame

SOURCE: Final = "kraken-ohlcvt"
PLAN = DEFAULT_SCAN


def segmented_samples(symbol: str, raw: bytes, start: datetime, end: datetime) -> list[Sample]:
    samples: list[Sample] = []
    minimum = native_block(SOURCE)
    start, end = history_interval(start, end, minimum)
    rows = read_archive_interval(raw, start, end)
    for times in continuous_runs(list(rows)):
        if len(times) < minimum:
            continue
        data = "\n".join(rows[t] for t in times).encode()
        bars = load_hourly(data, symbol, SOURCE).candles
        samples.extend(Sample(bar, bar.opened_at.hour, reset=i == 0) for i, bar in enumerate(bars))
    return samples


def coverage(samples: list[Sample], required: int) -> list[dict[str, object]]:
    split = len(samples) * 7 // 10
    rows = []
    for clock in PLAN.clocks(SOURCE, ()):
        block, gap = frame_limits(SOURCE, (), clock, PLAN.horizons, ())
        events = scan_frame(samples, SOURCE, clock, (), lambda: None)
        patterns = set(EVENTS) if clock == "base" else set(EVENTS) - SESSION_EVENTS
        for h in PLAN.horizons:
            shared = patterns.copy()
            counts = {}
            for period, window in (
                ("discovery", slice(None, split)),
                ("validation", slice(split, None)),
            ):
                pairs = match(samples[window], events[window], h, block, gap, (), lambda: None)
                enough_pairs = {key for (key, _), hits in pairs.items() if len(hits) >= MIN_PAIRS}
                enough_blocks = {
                    key
                    for (key, _), hits in pairs.items()
                    if len({i // block for i, _ in hits}) >= required
                }
                eligible = enough_pairs & enough_blocks & patterns
                shared &= eligible
                counts[period] = dict(
                    matched=len(pairs),
                    with_minimum_pairs=len(enough_pairs),
                    with_both=len(eligible),
                )
            rows.append(
                dict(
                    frame=clock,
                    horizon=h,
                    patterns=len(patterns),
                    both_periods=len(shared),
                    **counts,
                )
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--series", action="append", nargs=2, required=True, metavar=("PAIR", "CSV")
    )
    parser.add_argument("--start", required=True, type=datetime.fromisoformat)
    parser.add_argument("--end", required=True, type=datetime.fromisoformat)
    args = parser.parse_args()
    paths = dict(args.series)
    if len(paths) != len(args.series) or len(paths) > 4 or not paths.keys() <= INSTRUMENTS.keys():
        parser.error("Provide one archive per supported instrument, up to four")
    family = PLAN.family(SOURCE, (), len(paths), 1)
    required = minimum_blocks(family)
    results = {}
    seen = set()
    for symbol, path in sorted(paths.items()):
        raw = Path(path).read_bytes()
        digest = sha256(raw).hexdigest()
        if digest in seen:
            parser.error("Duplicate archive")
        seen.add(digest)
        samples = segmented_samples(symbol, raw, args.start, args.end)
        PLAN.validate(SOURCE, (), [len(samples)])
        results[symbol] = dict(
            sha256=digest,
            bars=len(samples),
            segments=sum(x.reset for x in samples),
            checks=coverage(samples, required),
        )
    print(
        encode_json(
            dict(
                start=args.start,
                end=args.end,
                minimum_segment=native_block(SOURCE),
                family=family,
                minimum_blocks=required,
                minimum_pairs=MIN_PAIRS,
                assets=results,
            )
        )
    )


if __name__ == "__main__":
    main()
