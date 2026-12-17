import argparse
import json
import re
import sys
from collections.abc import Callable
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode

MAX_RESPONSE = 1_048_576
PREFIX = "/api/ops/v1/"


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("Invalid paper audit response")
    return value


def collect(
    read: Callable[[str], object], reference: str, after: int, limit: int
) -> dict[str, object]:
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,64}", reference):
        raise ValueError("Enter a valid order or command reference")
    if not 0 <= after < 2**63 or not 1 <= limit <= 100:
        raise ValueError("Invalid journal cursor or page limit")
    state = _object(read("state"))
    if state.get("role") != "auditor" or state.get("mode") != "paper":
        raise ValueError("A paper auditor identity is required")

    query = urlencode({"reference": reference, "after": after, "limit": limit})
    page = _object(read("journal?" + query))
    events, cursor = page.get("items"), page.get("next_cursor")
    if not isinstance(events, list) or len(events) > limit:
        raise ValueError("Invalid journal page")
    trace = []
    previous = after
    for value in events:
        event = _object(value)
        sequence = event.get("id")
        when, kind = event.get("time"), event.get("kind")
        if (
            type(sequence) is not int
            or sequence <= previous
            or event.get("reference") != reference
            or not isinstance(when, str)
            or not isinstance(kind, str)
        ):
            raise ValueError("Invalid event in the journal trace")
        trace.append({"id": sequence, "time": when, "kind": kind})
        previous = sequence
    if cursor is not None and (type(cursor) is not int or cursor != previous or not trace):
        raise ValueError("Invalid next journal cursor")

    bot = state.get("state")
    runtime = _object(bot) if bot is not None else {}
    return {
        "reference": reference,
        "mode": "paper",
        "role": "auditor",
        "runner_status": runtime.get("status"),
        "runner_mode": runtime.get("mode"),
        "events": trace,
        "next_cursor": cursor,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Read a local paper audit trace")
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--after", type=int, default=0)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    connection = HTTPConnection("127.0.0.1", args.port, timeout=6)
    try:
        if not 1 <= args.port <= 65535:
            raise ValueError("Invalid workspace port")
        token = sys.stdin.readline(515)
        if not re.fullmatch(r"[A-Za-z0-9._~-]{1,512}\n?", token):
            raise ValueError("Supply the local paper auditor token on standard input")
        headers = {"Authorization": "Bearer " + token.rstrip("\n")}

        def read(path: str) -> object:
            connection.request("GET", PREFIX + path, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(f"Paper audit returned HTTP {response.status}")
            content = response.read(MAX_RESPONSE + 1)
            if len(content) > MAX_RESPONSE:
                raise ValueError("Paper audit response exceeds 1 MiB")
            return json.loads(content)

        payload = collect(read, args.reference, args.after, args.limit)
    except (OSError, HTTPException, UnicodeError, json.JSONDecodeError):
        print(json.dumps({"error": "The local paper audit could not be read"}), file=sys.stderr)
        return 2
    except ValueError as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    finally:
        connection.close()
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
