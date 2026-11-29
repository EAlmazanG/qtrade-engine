"""Machine-readable entry point for the reference replay."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path

from qtrade_engine.reference import Bar, replay


def encode_value(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported reference value: {type(value).__name__}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()

    try:
        raw = args.fixture.read_bytes()
        scenario = json.loads(raw, parse_float=Decimal)
        config = {key: Decimal(scenario[key]) for key in ("initial_cash", "threshold", "fee")}
        bars = [
            Bar(
                datetime.fromisoformat(item["opened_at"]),
                datetime.fromisoformat(item["closed_at"]),
                Decimal(item["opening"]),
                Decimal(item["closing"]),
            )
            for item in scenario["bars"]
        ]
        result = replay(bars, **config)
    except (OSError, ValueError, InvalidOperation, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2

    output = {
        "schema_version": 1,
        "model": "synthetic-next-bar-v1",
        "input_sha256": sha256(raw).hexdigest(),
        "parameters": config,
        "result": asdict(result),
    }
    print(json.dumps(output, default=encode_value, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
