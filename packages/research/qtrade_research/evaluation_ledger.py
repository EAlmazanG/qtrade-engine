import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from qtrade_research.backtest import encode_json


def record_evaluation(path: Path, report: dict[str, object]) -> str:
    evaluation_id = str(report["evaluation_id"])
    instrument = str(report["instrument"])
    start, end = (_canonical_time(report[key]) for key in ("first_opened_at", "last_closed_at"))
    with closing(sqlite3.connect(path)) as database, database:
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                id TEXT PRIMARY KEY,
                instrument TEXT NOT NULL,
                start TEXT NOT NULL,
                end TEXT NOT NULL,
                report TEXT NOT NULL
            )
            """
        )
        database.execute("BEGIN IMMEDIATE")
        recorded = database.execute(
            "SELECT report FROM evaluations WHERE id = ?", (evaluation_id,)
        ).fetchone()
        if recorded is not None:
            return str(recorded[0])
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
            (instrument, report["candidate_id"], report["source_experiment_id"]),
        ).fetchone()
        if previous is not None:
            raise ValueError("The candidate or source experiment already has a final evaluation")
        payload = encode_json(report)
        database.execute(
            "INSERT INTO evaluations VALUES (?, ?, ?, ?, ?)",
            (evaluation_id, instrument, start, end, payload),
        )
        return payload


def _canonical_time(value: object) -> str:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Evaluation bounds must include a timezone")
    return value.astimezone(UTC).isoformat(timespec="microseconds")
