import csv
import io
import json
import os
import re
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from qtrade_runner.store import audit, connect, migrate

from qtrade_ops.auth import Auth, Identity

ACTIONS = {"pause", "resume", "cancel_pending", "close_position"}
UID = re.compile(r"[0-9a-f]{64}")
EXPORT_COLUMNS = (
    "account",
    "venue",
    "event_at",
    "order_id",
    "instrument",
    "side",
    "quantity",
    "price",
    "price_currency",
    "fee",
    "fee_currency",
)


class OpsServer(ThreadingHTTPServer):
    def __init__(self, bind: tuple[str, int], path: Path, auth: Auth) -> None:
        self.path, self.auth = path, auth
        super().__init__(bind, Handler)


class Handler(BaseHTTPRequestHandler):
    server: OpsServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(8)

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _reply(self, status: int, value: object) -> None:
        self._body(status, "application/json", json.dumps(value).encode())

    def _body(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _actor(self) -> Identity | None:
        return self.server.auth.identity(
            self.headers.get("Authorization", ""), self.headers.get("Cf-Access-Jwt-Assertion", "")
        )

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/healthz":
            self._reply(200, {"status": "ok", "service": "ops-api"})
            return
        actor = self._actor()
        if actor is None:
            self._reply(401, {"error": "authentication_required"})
            return

        with connect(self.server.path) as db:
            if url.path == "/v1/state":
                bot = db.execute("SELECT * FROM bot WHERE id=1").fetchone()
                pending = db.execute(
                    "SELECT count(*) FROM commands WHERE status='queued'"
                ).fetchone()[0]
                self._reply(
                    200,
                    {
                        "state": dict(bot) if bot else None,
                        "pending_commands": pending,
                        "role": actor.role,
                        "version": os.environ.get("QTRADE_VERSION", "development"),
                        "mode": "paper",
                    },
                )
            elif url.path == "/v1/journal":
                try:
                    query = parse_qs(url.query)
                    order = query.get("order", ["asc"])[0]
                    if order not in ("asc", "desc"):
                        raise ValueError
                    after = int(query.get("after", ["0"])[0])
                    limit = int(query.get("limit", ["50"])[0])
                    reference = query.get("reference", [""])[0]
                    since = _timestamp(query.get("since", [""])[0])
                    until = _timestamp(query.get("until", [""])[0])
                    kind = query.get("kind", [""])[0]
                    if len(kind) > 48 or (since and until and since >= until):
                        raise ValueError
                    if not 0 <= after < 2**63 or not 1 <= limit <= 100 or len(reference) > 64:
                        raise ValueError
                except ValueError:
                    self._reply(400, {"error": "invalid_cursor"})
                    return
                descending = order == "desc"
                conditions = ["id < ?" if descending and after else "id > ?"]
                arguments: list[int | str] = [after]
                for clause, value in (
                    ("reference = ?", reference),
                    ("kind = ?", kind),
                    ("time >= ?", since),
                    ("time < ?", until),
                ):
                    if value:
                        conditions.append(clause)
                        arguments.append(value)
                sort = "id DESC" if descending else "id ASC"
                rows = db.execute(
                    f"SELECT * FROM journal WHERE {' AND '.join(conditions)} "
                    f"ORDER BY {sort} LIMIT ?",
                    (*arguments, limit + 1),
                ).fetchall()
                self._reply(
                    200,
                    {
                        "items": [
                            {**dict(row), "payload": json.loads(row["payload"])}
                            for row in rows[:limit]
                        ],
                        "next_cursor": rows[limit - 1]["id"] if len(rows) > limit else None,
                    },
                )
            elif url.path == "/v1/fills.csv":
                csv_file = io.StringIO(newline="")
                writer = csv.DictWriter(csv_file, fieldnames=EXPORT_COLUMNS)
                writer.writeheader()
                for execution in db.execute(
                    f"SELECT {', '.join(EXPORT_COLUMNS)} FROM executions ORDER BY journal_id"
                ):
                    writer.writerow(dict(execution))
                self._body(200, "text/csv; charset=utf-8", csv_file.getvalue().encode())
            elif url.path.startswith("/v1/commands/"):
                command_id = url.path.removeprefix("/v1/commands/")
                row = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
                self._reply(
                    200 if row else 404, dict(row) if row else {"error": "command_not_found"}
                )
            else:
                self._reply(404, {"error": "not_found"})

    def do_POST(self) -> None:
        if self.path != "/v1/commands":
            self._reply(404, {"error": "not_found"})
            return
        actor = self._actor()
        if actor is None or actor.role != "operator":
            self._reply(401 if actor is None else 403, {"error": "operator_required"})
            return
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            self._reply(415, {"error": "json_required"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 4096:
                raise ValueError
            command = json.loads(self.rfile.read(size))
            command_id, action = command["id"], command["action"]
            if (
                set(command) != {"id", "action"}
                or not UID.fullmatch(command_id)
                or action not in ACTIONS
            ):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            self._reply(422, {"error": "invalid_command"})
            return

        time = datetime.now(UTC).isoformat()
        with connect(self.server.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            if row is not None:
                if (row["actor"], row["action"]) != (actor.actor, action):
                    self._reply(409, {"error": "command_conflict"})
                else:
                    self._reply(200, dict(row))
                return
            db.execute(
                "INSERT INTO commands VALUES (?,?,?,?,'queued',NULL)",
                (command_id, action, actor.actor, time),
            )
            audit(db, time, "command_queued", command_id, action=action, actor=actor.actor)
            saved = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
        self._reply(202, dict(saved))


def _timestamp(value: str) -> str:
    if not value:
        return ""
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp needs a timezone")
    return parsed.astimezone(UTC).isoformat()


def main() -> None:
    path = Path(os.environ["QTRADE_OPS_DB"])
    auth = Auth(Path(os.environ["QTRADE_OPS_AUTH"]))
    migrate(path)
    OpsServer(("0.0.0.0", 8081), path, auth).serve_forever()


if __name__ == "__main__":
    main()
