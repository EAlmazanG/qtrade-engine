import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, DecimalException
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from qtrade_runner.runner import load_config

HOUR = timedelta(hours=1)


def parse_hour(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Paper review bounds require explicit offsets")
    parsed = parsed.astimezone(UTC)
    if parsed.minute or parsed.second or parsed.microsecond:
        raise ValueError("Paper review bounds must align to UTC hours")
    return parsed


@dataclass(frozen=True)
class PaperProtocol:
    config_id: str
    registered_at: datetime
    start: datetime
    end: datetime
    minimum_decision_coverage: Decimal
    minimum_matched_executions: int
    maximum_feed_lag_ms: int
    maximum_decision_lag_ms: int

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-f0-9]{64}", self.config_id):
            raise ValueError("Expected the configuration identifier of an evidence-linked bot")
        start, end = parse_hour(self.start.isoformat()), parse_hour(self.end.isoformat())
        if self.registered_at.utcoffset() is None or self.registered_at > start or start >= end:
            raise ValueError("Register the paper protocol before its observation interval")
        coverage = self.minimum_decision_coverage
        if not coverage.is_finite() or not 0 < coverage <= 1:
            raise ValueError(
                "Minimum decision coverage must be a ratio greater than zero and at most one"
            )
        limits = (
            self.minimum_matched_executions,
            self.maximum_feed_lag_ms,
            self.maximum_decision_lag_ms,
        )
        if any(type(value) is not int or value < 0 for value in limits) or not (
            1 <= self.minimum_matched_executions <= (end - start) // HOUR
        ):
            raise ValueError("Enter valid execution count and latency limits")

    def document(self) -> dict[str, object]:
        terms = json.loads(json.dumps(asdict(self), default=str))
        body = {"schema_version": 1, **terms}
        identifier = sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())
        return {**body, "protocol_id": identifier.hexdigest()}


def read_protocol(path: Path) -> PaperProtocol:
    document = json.loads(path.read_bytes())
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError("Expected a paper protocol with schema version 1")
    protocol = PaperProtocol(
        document["config_id"],
        datetime.fromisoformat(document["registered_at"]),
        parse_hour(document["start"]),
        parse_hour(document["end"]),
        Decimal(document["minimum_decision_coverage"]),
        document["minimum_matched_executions"],
        document["maximum_feed_lag_ms"],
        document["maximum_decision_lag_ms"],
    )
    if protocol.document() != document:
        raise ValueError("Paper protocol identity or fields do not match")
    return protocol


def main() -> int:
    parser = argparse.ArgumentParser(description="Register a local supervised paper protocol")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--start", type=parse_hour, required=True)
    parser.add_argument("--end", type=parse_hour, required=True)
    parser.add_argument("--minimum-decision-coverage", required=True)
    parser.add_argument("--minimum-matched-executions", type=int, required=True)
    parser.add_argument("--maximum-feed-lag-ms", type=int, required=True)
    parser.add_argument("--maximum-decision-lag-ms", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        if not config.research_evidence:
            raise ValueError("Use an evidence-linked paper configuration")
        protocol = PaperProtocol(
            config.id,
            datetime.now(UTC),
            args.start,
            args.end,
            Decimal(args.minimum_decision_coverage),
            args.minimum_matched_executions,
            args.maximum_feed_lag_ms,
            args.maximum_decision_lag_ms,
        )
        with NamedTemporaryFile(dir=args.output.parent, mode="w") as stage:
            json.dump(protocol.document(), stage, sort_keys=True)
            stage.write("\n")
            stage.flush()
            args.output.hardlink_to(stage.name)
    except (OSError, ValueError, DecimalException, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2
    print(json.dumps({"protocol_id": protocol.document()["protocol_id"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
