import json
import os
from dataclasses import dataclass, field
from typing import BinaryIO

MAX_CREDENTIAL_BYTES = 4096


@dataclass(frozen=True)
class MarketCredentials:
    alpaca_key: str = field(repr=False)
    alpaca_secret: str = field(repr=False)
    massive_key: str | None = field(default=None, repr=False)

    def alpaca_headers(self) -> dict[str, str]:
        return {"APCA-API-KEY-ID": self.alpaca_key, "APCA-API-SECRET-KEY": self.alpaca_secret}

    def massive_headers(self) -> dict[str, str]:
        if self.massive_key is None:
            raise ValueError("Massive history requires the massive.basic.market-data credential")
        return {"Authorization": "Bearer " + self.massive_key}


def credential_token(value: object) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 1024
        or any(not 33 <= ord(character) <= 126 for character in value)
    ):
        raise ValueError("Market-data credential is missing or malformed")
    return value


def read_credentials(source: BinaryIO, *, massive: bool) -> MarketCredentials:
    raw = source.read(MAX_CREDENTIAL_BYTES + 1)
    if len(raw) > MAX_CREDENTIAL_BYTES:
        raise ValueError("Market-data credentials exceed the input limit")
    try:
        payload: object = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("Invalid market-data credential bundle") from None
    expected = {"alpaca_key", "alpaca_secret"}
    if massive:
        expected.add("massive_key")
    if not isinstance(payload, dict) or payload.keys() != expected:
        raise ValueError("Market-data credential bundle does not match the requested provider")
    return MarketCredentials(
        credential_token(payload["alpaca_key"]),
        credential_token(payload["alpaca_secret"]),
        credential_token(payload["massive_key"]) if massive else None,
    )


def environment_credentials(*, massive: bool) -> MarketCredentials:
    return MarketCredentials(
        credential_token(os.environ.get("APCA_API_KEY_ID")),
        credential_token(os.environ.get("APCA_API_SECRET_KEY")),
        credential_token(os.environ.get("MASSIVE_API_KEY")) if massive else None,
    )
