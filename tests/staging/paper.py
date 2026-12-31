import argparse
import csv
import hashlib
import json
import os
import secrets
import subprocess
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "infra/compose/compose.ops.yaml"
STAGING_VARIABLES = {
    "QTRADE_OPS_WEB_IMAGE",
    "QTRADE_OPS_PY_IMAGE",
    "QTRADE_INGRESS_NETWORK",
    "QTRADE_OPS_AUTH_FILE",
    "QTRADE_PAPER_CONFIG_FILE",
}
PROBE = """
import json, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

payload = json.load(sys.stdin)
body = payload["body"]
headers = {"Authorization": "Bearer " + payload["token"]} if payload["token"] else {}
if body is not None:
    headers["Content-Type"] = "application/json"
request = Request("http://qtrade-ops-web:8080" + payload["path"], headers=headers,
                  data=json.dumps(body).encode() if body is not None else None)
try:
    response = urlopen(request, timeout=3)
except HTTPError as error:
    response = error
with response:
    print(json.dumps([response.status, response.read().decode()]))
"""


def docker(*args: str, data: bytes | None = None, check: bool = True, exit_code: int = 0) -> bytes:
    completed = subprocess.run(
        ["docker", *args],
        cwd=ROOT,
        input=data,
        capture_output=True,
        timeout=300,
        env={key: value for key, value in os.environ.items() if key not in STAGING_VARIABLES},
    )
    if check and completed.returncode != exit_code:
        raise RuntimeError(
            completed.stderr.decode(errors="replace") or f"Docker exited {completed.returncode}"
        )
    return completed.stdout


def wait_until(check: Callable[[], bool], message: str, timeout: float = 60) -> None:
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except (AssertionError, RuntimeError) as error:
            last_error = error
        time.sleep(1)
    raise AssertionError(message) from last_error


class Stage:
    def __init__(self, scratch: Path, image: str) -> None:
        self.name = image
        self.ingress = image + "-ingress"
        self.portal = image + "-portal"
        self.guard = image + "-old-ip"
        self.projects = [image]
        self.envfile = scratch / "compose.env"
        self.tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "auditor")}
        auth = scratch / "auth.json"
        auth.write_text(
            json.dumps(
                {
                    "bearer": {
                        f"staging-{role}": {
                            "role": role,
                            "sha256": hashlib.sha256(token.encode()).hexdigest(),
                        }
                        for role, token in self.tokens.items()
                    }
                }
            )
        )
        auth.chmod(0o644)
        self.auth = auth
        override = scratch / "verification.json"
        mounts = [
            f"{file}:/verify/{file.name}:ro"
            for file in (
                ROOT / "tests/staging/paper_fixture.py",
                ROOT / "tests/fixtures/hourly-backtest.csv",
            )
        ]
        override.write_text(json.dumps({"services": {"paper-runner": {"volumes": mounts}}}))
        self.override = override

    def build(self, release: str) -> None:
        for kind in ("python", "web"):
            build_args = ["--build-arg", f"QTRADE_VERSION=staging-{release}"]
            docker(
                "build",
                "-q",
                "-f",
                f"infra/docker/ops-{kind}.Dockerfile",
                *(build_args if kind == "python" else []),
                "--label",
                f"org.opencontainers.image.version=staging-{release}",
                "-t",
                f"{self.name}-{kind}:{release}",
                ".",
            )

    def select(self, release: str) -> None:
        self.envfile.write_text(
            f"QTRADE_OPS_WEB_IMAGE={self.name}-web:{release}\n"
            f"QTRADE_OPS_PY_IMAGE={self.name}-python:{release}\n"
            f"QTRADE_INGRESS_NETWORK={self.ingress}\n"
            f"QTRADE_OPS_AUTH_FILE='{self.auth}'\n"
            f"QTRADE_PAPER_CONFIG_FILE='{ROOT / 'tests/fixtures/paper-operations-config.json'}'\n"
        )

    def compose(
        self,
        *args: str,
        project: str | None = None,
        data: bytes | None = None,
        check: bool = True,
        exit_code: int = 0,
    ) -> bytes:
        return docker(
            "compose",
            "--env-file",
            str(self.envfile),
            "-p",
            project or self.name,
            "-f",
            str(COMPOSE),
            "-f",
            str(self.override),
            *args,
            data=data,
            check=check,
            exit_code=exit_code,
        )

    def start(self, *, live: bool = False, project: str | None = None) -> None:
        services = ["ops-api", "ops-web"]
        if live:
            services.append("paper-runner")
        self.compose("up", "-d", "--wait", "--wait-timeout", "60", *services, project=project)

    def request(
        self, path: str, role: str = "auditor", body: dict[str, str] | None = None
    ) -> tuple[int, str]:
        request = json.dumps({"path": path, "token": self.tokens.get(role), "body": body}).encode()
        code, response = json.loads(
            docker("exec", "-i", self.portal, "python", "-c", PROBE, data=request)
        )
        return int(code), str(response)

    def api(
        self,
        path: str,
        role: str = "auditor",
        body: dict[str, str] | None = None,
        expected: int = 200,
    ) -> Any:
        code, response = self.request(f"/api/ops/v1/{path}", role, body)
        assert code == expected, f"{path} returned HTTP {code}, expected {expected}"
        return json.loads(response)

    def command(
        self, number: int, action: str, expected: int = 202, role: str = "operator"
    ) -> dict[str, Any]:
        return self.api("commands", role, {"id": f"{number:064x}", "action": action}, expected)

    def run_fixture(
        self, phase: str, project: str | None = None, data: bytes | None = None, exit_code: int = 0
    ) -> bytes:
        return self.compose(
            "run",
            "--rm",
            "-T",
            "--no-deps",
            "paper-runner",
            "python",
            "/verify/paper_fixture.py",
            phase,
            project=project,
            data=data,
            exit_code=exit_code,
        )

    def web_ip(self) -> str:
        web = self.compose("ps", "-q", "ops-web").decode().strip()
        template = '{{(index .NetworkSettings.Networks "' + self.ingress + '").IPAddress}}'
        return docker("inspect", "-f", template, web).decode().strip()

    def recover(self) -> str:
        root = self.request("/", role="")
        assert root[0] == 200 and "Paper operations" in root[1]
        assert 'href="/theme.css"' in root[1]
        theme = self.request("/theme.css", role="")
        assert theme[0] == 200 and "--text-title:" in theme[1]
        assert self.request("/api/ops/v1/state", role="")[0] == 401
        assert self.api("state")["role"] == "auditor"
        assert self.api("state", "operator")["role"] == "operator"
        self.command(1, "resume", 403, "auditor")
        resume = self.command(1, "resume")
        assert self.command(1, "resume", 200) == resume
        self.run_fixture("crash", exit_code=73)
        journal = self.api("journal")["items"]
        intent = next(event for event in journal if event["kind"] == "order_intent")
        order_id = intent["reference"]
        assert self.request("/api/ops/v1/fills.csv")[1].count("\n") == 1
        self.run_fixture("recover")
        trace = self.api(f"journal?reference={order_id}")["items"]
        assert [event["kind"] for event in trace] == ["signal", "order_intent", "order_filled"]
        self.command(2, "resume")
        self.run_fixture("stale")
        assert self.api("state")["state"]["status"] == "stale_feed"
        assert self.api(f"commands/{2:064x}")["outcome"] == "stale_feed"
        self.run_fixture("ready")
        assert self.api("state")["state"]["status"] == "ready"
        self.command(3, "pause")
        self.run_fixture("pause")
        assert self.api("state")["state"]["mode"] == "paused"
        code, csv_text = self.request("/api/ops/v1/fills.csv")
        assert code == 200
        rows = list(csv.DictReader(csv_text.splitlines()))
        assert rows == [
            {
                "account": "paper",
                "venue": "paper",
                "event_at": "2026-01-01T10:00:00+00:00",
                "order_id": order_id,
                "instrument": "BTC/EUR",
                "side": "buy",
                "quantity": "2",
                "price": "104.03",
                "price_currency": "EUR",
                "fee": "1.0403",
                "fee_currency": "EUR",
            }
        ]
        assert self.api("state")["state"]["cash"] == "790.8997"
        return csv_text

    def releases_and_restore(self, expected_csv: str) -> None:
        original_ip = self.web_ip()
        self.compose("stop", "ops-web")
        self.compose("rm", "-f", "ops-web")
        docker(
            "run",
            "-d",
            "--name",
            self.guard,
            "--network",
            self.ingress,
            "--ip",
            original_ip,
            f"{self.name}-python:a",
            "sleep",
            "300",
        )
        for release in ("b", "a"):
            self.select(release)
            self.start()
            wait_until(
                lambda release=release: self.api("state")["version"] == f"staging-{release}",
                f"The portal did not recover after switching to release {release}",
            )
            assert self.web_ip() != original_ip
            assert self.request("/api/ops/v1/fills.csv") == (200, expected_csv)
            assert self.api(f"commands/{3:064x}")["status"] == "applied"

        self.compose("stop")
        data = self.run_fixture("backup")
        self.compose("down")
        restored = self.name + "-restore"
        self.projects.append(restored)
        self.run_fixture("restore", project=restored, data=data)
        self.start(project=restored)
        self.run_fixture("restore-check", project=restored)
        wait_until(
            lambda: self.api("state")["state"]["status"] == "ready",
            "The restored account did not reconcile",
        )
        assert self.api("state")["state"]["mode"] == "paused"
        assert self.request("/api/ops/v1/fills.csv") == (200, expected_csv)
        assert self.api(f"commands/{3:064x}")["status"] == "applied"

        self.command(4, "cancel_pending")
        self.command(5, "close_position")
        self.run_fixture("close", project=restored)
        for number in (4, 5):
            assert self.api(f"commands/{number:064x}")["status"] == "applied"
        state = self.api("state")["state"]
        assert state["quantity"] == "0" and Decimal(state["cash"]) == Decimal("993.82")
        code, csv_text = self.request("/api/ops/v1/fills.csv")
        assert code == 200
        rows = list(csv.DictReader(csv_text.splitlines()))
        assert [(row["side"], row["quantity"], row["price"], row["fee"]) for row in rows] == [
            ("buy", "2", "104.03", "1.0403"),
            ("sell", "2", "101.97", "1.0197"),
        ]

    def live(self) -> None:
        self.start(live=True)
        wait_until(
            lambda: self.api("state")["state"]["status"] == "ready",
            "The public Kraken feed was not ready",
        )
        before = self.api("state")["state"]["quote_at"]
        assert before
        runner = self.compose("ps", "-q", "paper-runner").decode().strip()
        feed_network = self.name + "_feed-egress"
        docker("network", "disconnect", feed_network, runner)
        wait_until(
            lambda: self.api("state")["state"]["status"] == "stale_feed",
            "The runner did not report the feed outage",
        )
        docker("network", "connect", feed_network, runner)
        wait_until(
            lambda: (
                self.api("state")["state"]["status"] == "ready"
                and self.api("state")["state"]["quote_at"] > before
            ),
            "The public feed did not recover",
        )
        assert self.api("state")["state"]["mode"] == "paused"
        assert self.request("/api/ops/v1/fills.csv")[1].count("\n") == 1

    def cleanup(self) -> None:
        docker("rm", "-f", self.portal, self.guard, check=False)
        for project in reversed(self.projects):
            self.compose("down", "--volumes", "--remove-orphans", project=project, check=False)
        docker("network", "rm", self.ingress, check=False)
        for release in ("a", "b"):
            docker(
                "image",
                "rm",
                f"{self.name}-web:{release}",
                f"{self.name}-python:{release}",
                check=False,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify disposable paper operations in Compose")
    parser.add_argument(
        "--live", action="store_true", help="Check public feed disconnect and recovery"
    )
    options = parser.parse_args()
    endpoint = os.environ.get("DOCKER_HOST")
    context = os.environ.get("DOCKER_CONTEXT")
    if context or endpoint is None:
        endpoint = docker(
            "context",
            "inspect",
            *([context] if context else []),
            "--format",
            "{{.Endpoints.docker.Host}}",
        ).decode()
    if not endpoint.startswith("unix://"):
        parser.error("A local Docker Unix socket is required")
    with TemporaryDirectory(prefix="qtrade-paper-") as directory:
        stage = Stage(Path(directory), f"qtrade-paper-check-{secrets.token_hex(5)}")
        stage.select("a")
        try:
            stage.build("a")
            if not options.live:
                stage.build("b")
            docker("network", "create", "--internal", stage.ingress)
            docker(
                "run",
                "-d",
                "--name",
                stage.portal,
                "--network",
                stage.ingress,
                f"{stage.name}-python:a",
                "sleep",
                "600",
            )
            if options.live:
                stage.live()
                print("Public feed, stale state and recovery verified")
            else:
                stage.start()
                fills = stage.recover()
                print(
                    "Gateway roles, process crash, exact ledger and stale feed verified", flush=True
                )
                stage.releases_and_restore(fills)
                print("Stable portal link, release rollback and paired restore verified")
        finally:
            stage.cleanup()


if __name__ == "__main__":
    main()
