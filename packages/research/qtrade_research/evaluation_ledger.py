import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from qtrade_adapters.kraken import INSTRUMENTS

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    ResearchSourceFormat,
    encode_json,
)
from qtrade_research.experiment import digest


def reserve_final(
    path: Path,
    frozen: object,
    source_format: ResearchSourceFormat,
    first_opened_at: datetime,
    last_closed_at: datetime,
) -> dict[str, object]:
    if not isinstance(frozen, dict) or not isinstance(candidate := frozen.get("candidate"), dict):
        raise ValueError("Expected a frozen candidate")
    candidate_id = digest(candidate)
    if frozen.get("candidate_id") != candidate_id:
        raise ValueError("Frozen candidate identity does not match")
    instrument = candidate["instrument"]
    experiment_id = candidate["source_experiment_id"]
    start, end = map(_canonical_time, (first_opened_at, last_closed_at))
    cutoff = _canonical_time(datetime.fromisoformat(candidate["research_closed_at"]))
    if not cutoff <= start < end:
        raise ValueError("Reserve a positive interval starting after the research cutoff")
    if source_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT):
        if candidate.get("source_format") != source_format:
            raise ValueError("Reserve the frozen equity archive format")
    elif instrument not in INSTRUMENTS or candidate.get("source_format") is not None:
        raise ValueError("Reserve a Kraken archive for the frozen Kraken instrument")
    reservation = {
        "schema_version": 1,
        "candidate_id": candidate_id,
        "source_experiment_id": experiment_id,
        "instrument": instrument,
        "source_format": source_format,
        "first_opened_at": start,
        "last_closed_at": end,
    }
    reservation_id = digest(reservation)
    with closing(sqlite3.connect(path)) as database, database:
        _setup(database)
        database.execute("BEGIN IMMEDIATE")
        stored = database.execute(
            "SELECT id FROM reservations WHERE candidate = ? OR experiment = ?",
            (candidate_id, experiment_id),
        ).fetchone()
        if stored is not None:
            if stored[0] != reservation_id:
                raise ValueError("The candidate or source experiment already has a reservation")
        else:
            _require_unused(database, instrument, start, end, candidate_id, experiment_id)
            overlap = database.execute(
                "SELECT 1 FROM reservations WHERE instrument = ? AND start < ? AND end > ?",
                (instrument, end, start),
            ).fetchone()
            if overlap is not None:
                raise ValueError("The interval overlaps an existing final reservation")
            database.execute(
                "INSERT INTO reservations VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    reservation_id,
                    candidate_id,
                    experiment_id,
                    instrument,
                    source_format,
                    start,
                    end,
                ),
            )
    return {"reservation_id": reservation_id, **reservation}


def record_evaluation(path: Path, report: dict[str, object]) -> str:
    evaluation_id = str(report["evaluation_id"])
    instrument = str(report["instrument"])
    candidate_id = str(report["candidate_id"])
    experiment_id = str(report["source_experiment_id"])
    start, end = (_canonical_time(report[key]) for key in ("first_opened_at", "last_closed_at"))
    with closing(sqlite3.connect(path)) as database, database:
        _setup(database)
        database.execute("BEGIN IMMEDIATE")
        recorded = database.execute(
            "SELECT report FROM evaluations WHERE id = ?", (evaluation_id,)
        ).fetchone()
        if recorded is not None:
            return str(recorded[0])
        _require_unused(database, instrument, start, end, candidate_id, experiment_id)
        reservation = database.execute(
            """SELECT id, candidate, source_format, start, end FROM reservations
               WHERE instrument = ? AND
                 (candidate = ? OR experiment = ? OR (start < ? AND end > ?))""",
            (instrument, candidate_id, experiment_id, end, start),
        ).fetchone()
        if reservation is not None:
            reservation_id, reserved_candidate, source_format, reserved_start, reserved_end = (
                reservation
            )
            if (candidate_id, report["source_format"], start, end) != (
                reserved_candidate,
                source_format,
                reserved_start,
                reserved_end,
            ):
                raise ValueError(
                    "The final sample does not match its reserved candidate, format and interval"
                )
            report = {**report, "reservation_id": reservation_id}
        payload = encode_json(report)
        database.execute(
            "INSERT INTO evaluations VALUES (?, ?, ?, ?, ?)",
            (evaluation_id, instrument, start, end, payload),
        )
        return payload


def _setup(database: sqlite3.Connection) -> None:
    database.executescript(
        """
        CREATE TABLE IF NOT EXISTS evaluations (
            id TEXT PRIMARY KEY,
            instrument TEXT NOT NULL,
            start TEXT NOT NULL,
            end TEXT NOT NULL,
            report TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reservations (
            id TEXT PRIMARY KEY,
            candidate TEXT NOT NULL UNIQUE,
            experiment TEXT NOT NULL UNIQUE,
            instrument TEXT NOT NULL,
            source_format TEXT NOT NULL,
            start TEXT NOT NULL,
            end TEXT NOT NULL
        );
        """
    )


def _require_unused(
    database: sqlite3.Connection,
    instrument: str,
    start: str,
    end: str,
    candidate_id: str,
    experiment_id: str,
) -> None:
    used = database.execute(
        "SELECT id FROM evaluations WHERE instrument = ? AND start < ? AND end > ? LIMIT 1",
        (instrument, end, start),
    ).fetchone()
    if used is not None:
        raise ValueError("The final sample overlaps a previously evaluated window")
    previous = database.execute(
        """
        SELECT id FROM evaluations
        WHERE instrument = ?
          AND (json_extract(report, '$.candidate_id') = ?
            OR json_extract(report, '$.source_experiment_id') = ?)
        LIMIT 1
        """,
        (instrument, candidate_id, experiment_id),
    ).fetchone()
    if previous is not None:
        raise ValueError("The candidate or source experiment already has a final evaluation")


def _canonical_time(value: object) -> str:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Evaluation bounds must include a timezone")
    return value.astimezone(UTC).isoformat(timespec="microseconds")
