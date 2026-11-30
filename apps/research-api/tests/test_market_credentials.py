import argparse
import importlib.util
import io
import json
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import httpx
import pytest
from qtrade_research import alpaca
from qtrade_research.market_credentials import MAX_CREDENTIAL_BYTES, read_credentials

KEY = "fixture-canary-market-key"
SECRET = "fixture-canary-market-secret"
MASSIVE = "fixture-canary-secondary"
PROFILE = {"alpaca_key": KEY, "alpaca_secret": SECRET}


def input_stream(value: object) -> io.BytesIO:
    return io.BytesIO(json.dumps(value).encode())


def test_credential_input_is_scoped_and_errors_hide_values() -> None:
    credentials = read_credentials(input_stream(PROFILE), massive=False)
    assert credentials.alpaca_headers()["APCA-API-SECRET-KEY"] == SECRET
    assert KEY not in repr(credentials) and SECRET not in repr(credentials)
    for payload in (
        {**PROFILE, "massive_key": MASSIVE},
        {**PROFILE, "alpaca_secret": SECRET + "\r\n"},
    ):
        with pytest.raises(ValueError) as error:
            read_credentials(input_stream(payload), massive=False)
        assert SECRET not in str(error.value)
        assert MASSIVE not in str(error.value)

    with pytest.raises(ValueError, match="input limit"):
        read_credentials(io.BytesIO(b"x" * (MAX_CREDENTIAL_BYTES + 1)), massive=False)
    with pytest.raises(ValueError, match="Invalid market-data credential bundle"):
        read_credentials(io.BytesIO(b"invalid-" + SECRET.encode()), massive=False)


@pytest.fixture
def launcher() -> ModuleType:
    script = Path(__file__).resolve().parents[3] / "scripts/market_data_keychain.py"
    spec = importlib.util.spec_from_file_location("market_data_keychain", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_launcher_uses_only_a_pinned_image_and_private_mount(
    tmp_path: Path, launcher: ModuleType
) -> None:
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    image = "sha256:" + "a" * 64
    args = (private / "capture", "capture", date(2026, 11, 27), ["AAPL"], "alpaca", "iex")
    command = launcher.command(image, *args)
    assert command.count("--mount") == 1
    assert "--read-only" in command
    assert "--credentials-stdin" in command
    assert "-e" not in command and "--env" not in command
    assert image in command
    assert KEY not in str(command)
    with pytest.raises(ValueError, match="reviewed local image"):
        launcher.command("qtrade:latest", *args)
    private.chmod(0o755)
    with pytest.raises(ValueError, match="private output"):
        launcher.command(image, *args)


def test_launcher_delivers_keys_only_over_stdin(tmp_path: Path, launcher: ModuleType) -> None:
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    args = [
        "market-data.py",
        "--image",
        "sha256:" + "a" * 64,
        "--output",
        str(private / "capture"),
        "--operation",
        "capture",
        "--date",
        "2026-11-27",
        "--symbols",
        "AAPL",
    ]
    with (
        patch.object(sys, "platform", "darwin"),
        patch.object(sys, "argv", args),
        patch.object(launcher, "keychain_password", side_effect=[KEY, SECRET]) as lookup,
        patch.object(launcher.subprocess, "run") as docker,
    ):
        docker.return_value.returncode = 0
        assert launcher.main() == 0
    assert [call.args[0] for call in lookup.call_args_list] == list(launcher.ALPACA_ALIASES)
    assert json.loads(docker.call_args.kwargs["input"]) == PROFILE
    exported = docker.call_args.kwargs["env"]
    assert "APCA_API_KEY_ID" not in exported and "APCA_API_SECRET_KEY" not in exported
    assert KEY not in str(docker.call_args.args) and SECRET not in str(docker.call_args.args)


def test_revoked_credentials_never_reach_output_and_rotation_uses_new_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "capture"
    params = argparse.Namespace(
        command="history",
        provider="alpaca",
        feed="iex",
        date=date(2025, 3, 10),
        symbols=["AAPL"],
        output=target,
        credentials_stdin=True,
    )
    client = httpx.Client
    seen: list[tuple[str, str]] = []

    def reply(request: httpx.Request) -> httpx.Response:
        key, secret = request.headers["APCA-API-KEY-ID"], request.headers["APCA-API-SECRET-KEY"]
        seen.append((key, secret))
        if key == KEY:
            return httpx.Response(401, json={"message": secret})
        if request.url.path == "/v2/calendar":
            return httpx.Response(
                200, json=[{"date": "2025-03-10", "open": "09:30", "close": "16:00"}]
            )
        return httpx.Response(
            200,
            json={
                "bars": {
                    "AAPL": [
                        {
                            "t": "2025-03-10T13:30:00Z",
                            "o": 100,
                            "h": 101,
                            "l": 99,
                            "c": 100,
                            "v": 10,
                        }
                    ]
                }
            },
        )

    def simulated_client(*, headers: dict[str, str], timeout: int, trust_env: bool) -> httpx.Client:
        assert not trust_env
        return client(headers=headers, timeout=timeout, transport=httpx.MockTransport(reply))

    monkeypatch.setattr(alpaca.httpx, "Client", simulated_client)
    monkeypatch.setenv("APCA_API_KEY_ID", "must-not-use-inherited-environment")
    with patch.object(argparse.ArgumentParser, "parse_args", return_value=params):
        with patch.object(sys, "stdin", io.TextIOWrapper(input_stream(PROFILE))):
            assert alpaca.main() == 2
        failure = capsys.readouterr()
        assert "HTTP 401" in failure.err and KEY not in failure.err and SECRET not in failure.err
        assert not target.exists()
        rotated = {"alpaca_key": KEY + "-rotated", "alpaca_secret": SECRET + "-rotated"}
        with patch.object(sys, "stdin", io.TextIOWrapper(input_stream(rotated))):
            assert alpaca.main() == 0

    records = capsys.readouterr()
    assert json.loads(records.out)["observations"] == 1
    assert seen == [
        (KEY, SECRET),
        (rotated["alpaca_key"], rotated["alpaca_secret"]),
        (rotated["alpaca_key"], rotated["alpaca_secret"]),
    ]
    for path in target.iterdir():
        assert KEY.encode() not in path.read_bytes()
        assert SECRET.encode() not in path.read_bytes()
    assert KEY not in records.out + records.err and SECRET not in records.out + records.err
