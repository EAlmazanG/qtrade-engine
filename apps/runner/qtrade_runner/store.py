import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS bot (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    mode TEXT NOT NULL,
    config_id TEXT NOT NULL,
    instrument TEXT,
    cash TEXT NOT NULL,
    quantity TEXT NOT NULL,
    last_close TEXT,
    heartbeat TEXT,
    last_reconciled TEXT,
    quote_at TEXT,
    next_open_delay_ms INTEGER,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    outcome TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    side TEXT NOT NULL,
    quantity TEXT NOT NULL,
    price TEXT NOT NULL,
    fee TEXT NOT NULL,
    event_at TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY,
    time TEXT NOT NULL,
    kind TEXT NOT NULL,
    reference TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS journal_reference ON journal(reference, id);
CREATE INDEX IF NOT EXISTS journal_kind ON journal(kind, id);
CREATE TABLE IF NOT EXISTS executions (
    journal_id INTEGER PRIMARY KEY REFERENCES journal(id),
    account TEXT NOT NULL,
    venue TEXT NOT NULL,
    event_at TEXT NOT NULL,
    order_id TEXT NOT NULL,
    instrument TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    quantity TEXT NOT NULL,
    price TEXT NOT NULL,
    price_currency TEXT NOT NULL,
    fee TEXT NOT NULL,
    fee_currency TEXT NOT NULL
) STRICT;
CREATE TRIGGER IF NOT EXISTS project_execution
AFTER INSERT ON journal WHEN NEW.kind = 'order_filled'
BEGIN
    INSERT INTO executions VALUES (
        NEW.id, 'paper', NEW.payload ->> '$.venue', NEW.payload ->> '$.event_at',
        NEW.reference, NEW.payload ->> '$.instrument', NEW.payload ->> '$.side',
        NEW.payload ->> '$.quantity', NEW.payload ->> '$.price', NEW.payload ->> '$.fee_currency',
        NEW.payload ->> '$.fee', NEW.payload ->> '$.fee_currency'
    );
END;
INSERT INTO executions
SELECT id, 'paper', payload ->> '$.venue', payload ->> '$.event_at',
       reference, payload ->> '$.instrument', payload ->> '$.side',
       payload ->> '$.quantity', payload ->> '$.price', payload ->> '$.fee_currency',
       payload ->> '$.fee', payload ->> '$.fee_currency'
FROM journal
WHERE kind = 'order_filled' AND id > COALESCE((SELECT MAX(journal_id) FROM executions), 0);
"""


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    database = sqlite3.connect(path, timeout=10)
    database.row_factory = sqlite3.Row
    try:
        yield database
    finally:
        database.close()


def migrate(path: Path) -> None:
    with connect(path) as database:
        database.execute("PRAGMA journal_mode=WAL")
        database.executescript(SCHEMA)
        if not any(
            row["name"] == "instrument" for row in database.execute("PRAGMA table_info(bot)")
        ):
            database.execute("ALTER TABLE bot ADD COLUMN instrument TEXT")
        database.commit()


def audit(
    database: sqlite3.Connection, time: str, kind: str, reference: str, **payload: object
) -> None:
    database.execute(
        "INSERT INTO journal(time,kind,reference,payload) VALUES (?,?,?,?)",
        (time, kind, reference, json.dumps(payload, separators=(",", ":"), sort_keys=True)),
    )
