import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import ROUND_DOWN, Context, Decimal, localcontext
from hashlib import sha256
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from qtrade_adapters.kraken import HOUR, INSTRUMENTS, Dataset, load_hourly

from qtrade_research.experiment import check_budget, digest, identify, run_normalized_experiment
from qtrade_research.experiment_spec import Budget, ExperimentSpec
from qtrade_research.pattern_archive import read_history

MAX_MEMBER_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class Segment:
    opened_at: datetime
    closed_at: datetime
    bar_count: int
    member: str | None
    sha256: str | None


def _read(archive: ZipFile, name: str) -> bytes:
    entry = archive.getinfo(name)
    if entry.file_size > MAX_MEMBER_BYTES or entry.flag_bits & 1:
        raise ValueError("An archive member exceeds the upload size or is encrypted")
    return archive.read(entry)


def _segments(archive: ZipFile, instrument: str) -> tuple[int, list[Segment]]:
    if len(set(archive.namelist())) != len(archive.infolist()):
        raise ValueError("Prepared Kraken archive has duplicate entries")
    manifest = json.loads(_read(archive, "manifest.json"))
    if manifest["schema_version"] != 1 or manifest["source_format"] != "kraken-ohlcvt":
        raise ValueError("Expected a version 1 Kraken development archive")
    if instrument not in {source["instrument"] for source in manifest["sources"]}:
        raise ValueError("The instrument is missing from this archive")
    start, end = (datetime.fromisoformat(manifest[field]) for field in ("start", "end"))
    if start.utcoffset() is None or end.utcoffset() is None or end <= start or (end - start) % HOUR:
        raise ValueError("The study interval must contain a positive whole number of hours")
    previous = start
    segments = []
    for row in manifest["segments"]:
        opened_at = datetime.fromisoformat(row["first_opened_at"])
        closed_at = datetime.fromisoformat(row["last_closed_at"])
        count = row["bar_count"]
        if (
            type(count) is not int
            or count <= 0
            or not previous <= opened_at < closed_at <= end
            or closed_at - opened_at != count * HOUR
        ):
            raise ValueError("The prepared segments are misaligned or overlap")
        previous = closed_at
        files = row["files"]
        if not files:
            segments.append(Segment(opened_at, closed_at, count, None, None))
            continue
        selected = [item for item in files if item["instrument"] == instrument]
        block = opened_at.strftime("%Y%m%dT%H%MZ")
        expected = f"{block}/{INSTRUMENTS[instrument].symbol}_60.csv"
        if len(selected) != 1 or selected[0]["member"] != expected:
            raise ValueError("Segment archive file does not match the selected instrument")
        segments.append(Segment(opened_at, closed_at, count, expected, selected[0]["sha256"]))
    return (end - start) // HOUR, segments


def load_segment(archive: ZipFile, instrument: str, segment: Segment) -> Dataset:
    if segment.member is None:
        raise ValueError("Missing execution segment")
    data = _read(archive, segment.member)
    if sha256(data).hexdigest() != segment.sha256:
        raise ValueError("Segment file digest does not match the manifest")
    dataset = load_hourly(data, instrument, "kraken-ohlcvt")
    candles = dataset.candles
    if (
        len(candles) != segment.bar_count
        or candles[0].opened_at != segment.opened_at
        or candles[-1].closed_at != segment.closed_at
    ):
        raise ValueError("Segment candles do not match the declared bars and boundaries")
    return dataset


def verify_pattern_history(
    archive: ZipFile, instrument: str, segments: list[Segment], raw: bytes
) -> dict[str, object]:
    history = read_history(raw)
    manifest = json.loads(_read(archive, "manifest.json"))
    sources = [x["sha256"] for x in manifest["sources"] if x["instrument"] == instrument]
    if (
        history.format != "pattern-hourly"
        or history.symbol != instrument
        or sources != [history.source_sha256]
    ):
        raise ValueError("Pattern and execution sources differ")
    index = 0
    runs = 0
    for segment in segments:
        if segment.member is None:
            continue
        candles = load_segment(archive, instrument, segment).candles
        runs += 1
        for offset, candle in enumerate(candles):
            if index >= len(history.samples):
                raise ValueError("Pattern history ends before the execution history")
            sample = history.samples[index]
            if sample.bar != candle or (index and sample.reset != (offset == 0)):
                raise ValueError(
                    f"Pattern and execution histories differ at {candle.opened_at.isoformat()}"
                )
            index += 1
    if index != len(history.samples):
        raise ValueError("Pattern history contains unmatched observations")
    return {
        "archive_sha256": sha256(raw).hexdigest(),
        "source_sha256": history.source_sha256,
        "matched_bars": index,
        "matched_segments": runs,
    }


def run_prepared_batch(
    raw: bytes,
    instrument: str,
    spec: ExperimentSpec,
    budget: Budget,
    *,
    workers: int = 1,
    pattern_archive: bytes | None = None,
    segment_notional: Decimal | None = None,
    minimum_retained_coverage: Decimal | None = None,
) -> dict[str, object]:
    if instrument not in INSTRUMENTS:
        raise ValueError("Select a supported Kraken instrument")
    if budget.max_replays < 1 or budget.max_bar_work < 1:
        raise ValueError("Enter positive batch budget limits")
    if segment_notional is not None and (
        not segment_notional.is_finite() or not 0 < segment_notional <= spec.parameters.initial_cash
    ):
        raise ValueError("Segment notional must be positive and fit the starting cash")
    if minimum_retained_coverage is not None and (
        not minimum_retained_coverage.is_finite() or not 0 < minimum_retained_coverage <= 1
    ):
        raise ValueError(
            "Minimum retained coverage must be a ratio greater than zero and at most one"
        )

    identity: dict[str, object] = {
        "schema_version": 1,
        "protocol": "independent-kraken-segments-v1",
        "archive_sha256": sha256(raw).hexdigest(),
        "instrument": instrument,
        "specification": asdict(spec),
        "budget": asdict(budget),
        "segment_notional_eur": segment_notional,
    }
    if minimum_retained_coverage is not None:
        identity["minimum_retained_coverage"] = minimum_retained_coverage
    window = spec.windows
    minimum = window.warmup_bars + window.training_bars + window.gap_bars + 2 * window.test_bars
    try:
        with ZipFile(BytesIO(raw)) as archive, localcontext(Context(prec=34)):
            scheduled_hours, segments = _segments(archive, instrument)
            skipped = []
            planned_replays = planned_bar_work = scheduled_validation_hours = 0
            planned = []
            for segment in segments:
                reason = "not_exported" if segment.member is None else "insufficient_bars"
                if segment.member is None or segment.bar_count < minimum:
                    skipped.append({**asdict(segment), "reason": reason})
                    continue
                folds, replays, work = check_budget(segment.bar_count, spec)
                planned_replays += replays
                planned_bar_work += work
                scheduled_validation_hours += len(folds) * window.test_bars
                planned.append(segment)
            coverage: dict[str, object] = {}
            if minimum_retained_coverage is not None:
                retained_hours = sum(segment.bar_count for segment in planned)
                if retained_hours < minimum_retained_coverage * scheduled_hours:
                    raise ValueError(
                        f"Retained coverage is below {minimum_retained_coverage}: "
                        f"{retained_hours} of {scheduled_hours} scheduled hours"
                    )
                coverage["coverage"] = {
                    "scheduled_hours": scheduled_hours,
                    "shared_hours": sum(segment.bar_count for segment in segments),
                    "retained_hours": retained_hours,
                    "scheduled_validation_hours": scheduled_validation_hours,
                }
            if not planned:
                raise ValueError("No exported segment has two full validation windows")
            if planned_replays > budget.max_replays or planned_bar_work > budget.max_bar_work:
                raise ValueError("Prepared batch exceeds the aggregate replay or bar budget")

            if pattern_archive is not None:
                identity["pattern_history"] = verify_pattern_history(
                    archive, instrument, segments, pattern_archive
                )
            reports = []
            for segment in planned:
                assert segment.sha256 is not None
                dataset = load_segment(archive, instrument, segment)
                sized = spec
                if segment_notional is not None:
                    quantity = (segment_notional / dataset.candles[0].opening).quantize(
                        Decimal("0.00000001"), rounding=ROUND_DOWN
                    )
                    if quantity == 0:
                        raise ValueError("Segment notional is too small for the replay quantity")
                    quantity = Decimal(format(quantity.normalize(), "f"))
                    sized = replace(
                        spec, parameters=replace(spec.parameters, order_quantity=quantity)
                    )
                experiment = identify(segment.sha256, instrument, "kraken-ohlcvt", sized)
                reports.append(
                    {
                        **asdict(segment),
                        "report": asdict(
                            run_normalized_experiment(dataset, experiment, workers=workers)
                        ),
                    }
                )
                del dataset
    except (BadZipFile, KeyError, NotImplementedError, OverflowError, TypeError) as error:
        raise ValueError("Invalid prepared Kraken development archive") from error
    return {
        "schema_version": 1,
        "batch_id": digest(identity),
        "identity": identity,
        "planned_replays": planned_replays,
        "planned_bar_work": planned_bar_work,
        "skipped": skipped,
        "segments": reports,
        **coverage,
    }
