import json
import secrets
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

DEFAULT_CONFIG = {
    "instrument": "BTC/EUR",
    "threshold": "60000",
    "order_quantity": "0.0005",
    "initial_cash": "1000",
    "max_notional": "300",
    "max_loss": "100",
    "costs": {
        "commission_bps": "26",
        "minimum_fee": "0",
        "spread_bps": "10",
        "slippage_bps": "5",
    },
}


def create_once(path: Path, value: object) -> bool:
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as file:
        json.dump(value, file)
        file.write("\n")
        file.flush()
        scratch = Path(file.name)
        scratch.chmod(0o644)
        try:
            path.hardlink_to(scratch)
        except FileExistsError:
            return False
    return True


def provision(auth: Path, config: Path, directory: Path) -> str | None:
    default_auth = directory / "auth.json"
    default_config = directory / "config.json"
    local_directory = directory.resolve()
    if auth.name == default_auth.name and auth.parent.resolve() == local_directory:
        auth = default_auth
    if config.name == default_config.name and config.parent.resolve() == local_directory:
        config = default_config
    for path, default in ((auth, default_auth), (config, default_config)):
        if path != default and not path.is_file():
            raise ValueError(f"Local paper input does not exist: {path}")

    if auth == default_auth or config == default_config:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or directory.stat().st_mode & 0o077:
            raise ValueError("Require a private var/local-paper directory (mode 0700)")
    for path, default in ((auth, default_auth), (config, default_config)):
        if path == default and (path.is_symlink() or path.exists() and not path.is_file()):
            raise ValueError(f"Expected a local paper file: {path}")

    if config == default_config and not config.exists():
        create_once(config, DEFAULT_CONFIG)
    if auth != default_auth or auth.exists():
        return None

    token = secrets.token_urlsafe(32)
    return token if create_once(
        auth,
        {"bearer": {"local-operator": {"role": "operator", "sha256": sha256(token.encode()).hexdigest()}}},
    ) else None


def main() -> None:
    try:
        configuration = json.load(sys.stdin)["secrets"]
        token = provision(
            Path(configuration["local-paper-auth"]["file"]),
            Path(configuration["local-paper-config"]["file"]),
            Path.cwd() / "var/local-paper",
        )
    except (OSError, KeyError, ValueError) as error:
        raise SystemExit(f"Could not provision local paper operations: {error}") from None
    if token:
        print("Local paper operator token (displayed once): " + token)


if __name__ == "__main__":
    main()
