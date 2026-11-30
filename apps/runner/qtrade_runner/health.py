import os
from datetime import UTC, datetime
from pathlib import Path

from qtrade_runner.store import connect

with connect(Path(os.environ["QTRADE_OPS_DB"])) as database:
    row = database.execute("SELECT heartbeat FROM bot WHERE id=1").fetchone()
    seen = row["heartbeat"] if row else None
    raise SystemExit(
        0 if seen and (datetime.now(UTC) - datetime.fromisoformat(seen)).total_seconds() < 90 else 1
    )
