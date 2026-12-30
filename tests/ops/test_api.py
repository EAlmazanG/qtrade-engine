import base64
import csv
import json
import secrets
import subprocess
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import time
from unittest import TestCase

from qtrade_ops.auth import Auth
from qtrade_ops.server import OpsServer
from qtrade_runner.store import audit, connect, migrate


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class OpsAccessTest(TestCase):
    def setUp(self) -> None:
        local = TemporaryDirectory()
        self.addCleanup(local.cleanup)
        self.root = Path(local.name)
        self.operator, self.auditor = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.config = self.root / "auth.json"
        self.config.write_text(
            json.dumps(
                {
                    "bearer": {
                        "operator-test": {
                            "role": "operator",
                            "sha256": sha256(self.operator.encode()).hexdigest(),
                        },
                        "auditor-test": {
                            "role": "auditor",
                            "sha256": sha256(self.auditor.encode()).hexdigest(),
                        },
                    }
                }
            )
        )

    def test_auditor_cannot_mutate_and_operator_retries_are_idempotent(self) -> None:
        path = self.root / "operations.sqlite3"
        migrate(path)
        server = OpsServer(("127.0.0.1", 0), path, Auth(self.config))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method: str, endpoint: str, token: str = "", action: str = "pause"):
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                client.request(
                    method,
                    endpoint,
                    json.dumps({"id": "b" * 64, "action": action}) if method == "POST" else None,
                    {"Content-Type": "application/json", "Authorization": "Bearer " + token},
                )
                response = client.getresponse()
                return response.status, json.load(response)
            finally:
                client.close()

        self.assertEqual(call("GET", "/v1/state")[0], 401)
        self.assertEqual(call("GET", "/v1/state", self.auditor)[1]["role"], "auditor")
        self.assertEqual(call("POST", "/v1/commands", self.auditor)[0], 403)
        first = call("POST", "/v1/commands", self.operator)
        repeat = call("POST", "/v1/commands", self.operator)
        self.assertEqual((first[0], repeat[0]), (202, 200))
        self.assertEqual(first[1], repeat[1])
        self.assertEqual(call("POST", "/v1/commands", self.operator, "resume")[0], 409)
        journal = call("GET", "/v1/journal?reference=" + "b" * 64, self.auditor)
        self.assertEqual([entry["kind"] for entry in journal[1]["items"]], ["command_queued"])

        with connect(path) as db, db:
            audit(
                db,
                "2026-01-01T00:00:00+00:00",
                "order_filled",
                "test-order",
                venue="paper",
                event_at="2026-01-01T00:00:00+00:00",
                instrument="BTC/EUR",
                side="buy",
                quantity="0.00010",
                price="10000.00",
                fee="0.0026",
                fee_currency="EUR",
            )
        endpoint = "/v1/journal?order=desc&limit=1"
        latest = call("GET", endpoint, self.auditor)[1]
        self.assertEqual(latest["items"][0]["kind"], "order_filled")
        with connect(path) as db, db:
            audit(db, "2026-01-02T00:00:00+00:00", "runner_status", "bot", status="ready")
        earlier = call("GET", endpoint + "&after=" + str(latest["next_cursor"]), self.auditor)[1]
        self.assertEqual(earlier["items"], journal[1]["items"])
        self.assertIsNone(earlier["next_cursor"])
        self.assertEqual(
            call("GET", "/v1/journal?limit=1", self.auditor)[1]["items"],
            earlier["items"],
        )
        filtered = call("GET", endpoint + "&kind=order_filled", self.auditor)[1]
        self.assertEqual(filtered["items"], latest["items"])
        self.assertIsNone(filtered["next_cursor"])
        self.assertEqual(call("GET", "/v1/journal?order=invalid", self.auditor)[0], 400)
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            client.request(
                "GET", "/v1/fills.csv", headers={"Authorization": "Bearer " + self.auditor}
            )
            export = client.getresponse()
            self.assertEqual(export.status, 200)
            self.assertEqual(export.headers["Content-Type"], "text/csv; charset=utf-8")
            self.assertEqual(
                list(csv.DictReader(export.read().decode().splitlines())),
                [
                    {
                        "account": "paper",
                        "venue": "paper",
                        "event_at": "2026-01-01T00:00:00+00:00",
                        "order_id": "test-order",
                        "instrument": "BTC/EUR",
                        "side": "buy",
                        "quantity": "0.00010",
                        "price": "10000.00",
                        "price_currency": "EUR",
                        "fee": "0.0026",
                        "fee_currency": "EUR",
                    }
                ],
            )
        finally:
            client.close()

    def test_access_assertion_requires_matching_signature_claims_and_role(self) -> None:
        issuer = "https://example.cloudflareaccess.com"
        self.config.write_text(
            json.dumps(
                {
                    "access": {
                        "issuer": issuer,
                        "audience": "paper-testing",
                        "subjects": {"subject-a": "auditor"},
                    }
                }
            )
        )
        auth = Auth(self.config)
        key = self.root / "key.pem"
        cert = self.root / "cert.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=paper-fixture",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ],
            check=True,
            capture_output=True,
        )
        auth._certs = {"fixture": cert.read_text()}
        auth._expires = time() + 100
        base = {
            "iss": issuer,
            "aud": ["paper-testing"],
            "sub": "subject-a",
            "exp": int(time() + 60),
        }

        def sign(claims: dict[str, object]) -> str:
            message = (
                b64(b'{"alg":"RS256","kid":"fixture"}') + "." + b64(json.dumps(claims).encode())
            )
            signature = subprocess.check_output(
                ["openssl", "dgst", "-sha256", "-sign", str(key)], input=message.encode()
            )
            return message + "." + b64(signature)

        valid = sign(base)
        identity = auth.identity("", valid)
        self.assertIsNotNone(identity)
        assert identity is not None
        self.assertEqual(identity.role, "auditor")
        for changes in (
            {"aud": ["different"]},
            {"sub": "unknown"},
            {"exp": int(time() - 10)},
            {"iss": "https://other.cloudflareaccess.com"},
            {"nbf": int(time() + 10)},
        ):
            self.assertIsNone(auth.identity("", sign({**base, **changes})))
        altered = valid.split(".")
        altered[1] = b64(json.dumps({**base, "exp": int(time() + 200)}).encode())
        self.assertIsNone(auth.identity("", ".".join(altered)))
        self.assertIsNone(auth.identity("", ".".join([b64(b"[]"), *altered[1:]])))
