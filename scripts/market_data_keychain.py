import argparse
import json
import os
import re
import stat
import subprocess
import sys
from datetime import date
from pathlib import Path

KEYCHAIN = "/usr/bin/security"
DOCKER = "/Applications/Docker.app/Contents/Resources/bin/docker"
ALPACA_ALIASES = ("alpaca.paper.market-data.key-id", "alpaca.paper.market-data.secret-key")
MASSIVE_ALIAS = "massive.basic.market-data.api-key"


def keychain_password(alias: str) -> str:
    result = subprocess.run(
        [
            KEYCHAIN,
            "find-generic-password",
            "-s",
            "qtrade-engine/" + alias,
            "-a",
            "qtrade-engine",
            "-w",
        ],
        capture_output=True,
        check=False,
        timeout=120,
    )
    if result.returncode:
        raise ValueError(f"Keychain access denied or item missing for {alias}")
    return result.stdout.decode("utf-8").removesuffix("\n")


def output_parent(path: Path) -> Path:
    parent = path.parent.resolve(strict=True)
    metadata = parent.stat()
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_mode & 0o077
    ):
        raise ValueError("Use a private output parent directory owned by the operator (mode 0700)")
    if (
        path.exists()
        or path.is_symlink()
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", path.name)
    ):
        raise ValueError("Choose a new snapshot directory with a simple name")
    return parent


def command(
    image: str,
    output: Path,
    operation: str,
    day: date,
    symbols: list[str],
    provider: str,
    feed: str,
) -> list[str]:
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("Specify the reviewed local image ID as sha256:<64 hex digits>")
    parent = output_parent(output)
    if "," in str(parent):
        raise ValueError("The output parent path must not contain a comma")
    socket = Path.home() / ".docker/run/docker.sock"
    arguments = [
        DOCKER,
        "--host",
        f"unix://{socket}",
        "run",
        "--rm",
        "--interactive",
        "--pull",
        "never",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--mount",
        f"type=bind,source={parent},target=/output",
        "--entrypoint",
        "/opt/venv/bin/python",
        image,
        "-m",
        "qtrade_research.alpaca",
        operation,
        "--date",
        day.isoformat(),
        "--output",
        "/output/" + output.name,
        "--credentials-stdin",
    ]
    if operation == "history":
        arguments += ["--provider", provider, "--feed", feed]
    return [*arguments, "--symbols", *symbols]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a reviewed market-data capture image on macOS"
    )
    parser.add_argument(
        "--image", required=True, help="Local sha256 image ID reviewed by the operator"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    parser.add_argument("--symbols", nargs="+", required=True)
    parser.add_argument("--operation", choices=("capture", "history"), required=True)
    parser.add_argument("--provider", choices=("alpaca", "massive"), default="alpaca")
    parser.add_argument("--feed", choices=("iex", "sip"), default="iex")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This launcher requires macOS and local Docker Desktop")
    if args.operation == "capture" and (args.provider, args.feed) != ("alpaca", "iex"):
        parser.error("Capture supports only Alpaca IEX")
    if args.provider == "massive" and args.feed != "sip":
        parser.error("Massive history requires SIP")

    try:
        execution = command(
            args.image,
            args.output,
            args.operation,
            args.date,
            args.symbols,
            args.provider,
            args.feed,
        )
        credentials = {
            "alpaca_key": keychain_password(ALPACA_ALIASES[0]),
            "alpaca_secret": keychain_password(ALPACA_ALIASES[1]),
        }
        if args.provider == "massive":
            credentials["massive_key"] = keychain_password(MASSIVE_ALIAS)
        return subprocess.run(
            execution,
            input=json.dumps(credentials).encode("utf-8"),
            check=False,
            env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
        ).returncode
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
