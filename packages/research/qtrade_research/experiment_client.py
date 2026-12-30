import json
import re
from http.client import HTTPConnection


def queue_request(port: int, action: str, identifier: str | None, payload: bytes | None) -> bytes:
    if not 1 <= port <= 65535:
        raise ValueError("The API port must be between 1 and 65535")
    if identifier is not None and re.fullmatch(r"[0-9a-f]{64}", identifier) is None:
        raise ValueError("Expected a 64-character lowercase identifier")

    path = "/api/v1/experiments"
    if action in ("status", "report", "cancel", "retry"):
        if identifier is None:
            raise ValueError("The experiment ID is required")
        path += f"/{identifier}"
    if action in ("report", "cancel", "retry"):
        path += f"/{action}"

    connection = HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        connection.request(
            "POST" if action in ("submit", "cancel", "retry") else "GET",
            path,
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        body = response.read()
        if response.status >= 400:
            value = json.loads(body)
            detail = value.get("detail") if isinstance(value, dict) else None
            message = detail.get("message") if isinstance(detail, dict) else None
            raise ValueError(message or f"Research API returned HTTP {response.status}")
        return body
    finally:
        connection.close()
