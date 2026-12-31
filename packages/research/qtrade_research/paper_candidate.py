import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from decimal import Decimal, DecimalException
from pathlib import Path

from qtrade_adapters.kraken import PAIR_KEYS, PAPER_MAX_LOOKBACK
from qtrade_engine.backtest import CloseThreshold, ExecutionCosts
from qtrade_engine.moving_average import MovingAverage

from qtrade_research.backtest import MODEL_VERSION, encode_json, validate_parameters
from qtrade_research.experiment import (
    base_protocol,
    digest,
    protocol_version,
)
from qtrade_research.experiment_spec import parse_rules
from qtrade_research.strategy_schema import MOVING, strategy_for_protocol

IDENTIFIER = re.compile(r"[a-f0-9]{64}")


def prepare(
    frozen: object,
    ledger: Path,
    evaluation_id: str,
    max_notional: Decimal,
    max_loss: Decimal,
) -> dict[str, object]:
    if not isinstance(frozen, dict) or not isinstance(candidate := frozen.get("candidate"), dict):
        raise ValueError("Expected a frozen research candidate")
    candidate_id = digest(candidate)
    experiment_id = candidate.get("source_experiment_id")
    if (
        frozen.get("candidate_id") != candidate_id
        or not IDENTIFIER.fullmatch(evaluation_id)
        or not isinstance(experiment_id, str)
        or not IDENTIFIER.fullmatch(experiment_id)
    ):
        raise ValueError("Research identifiers do not match")
    instrument = candidate.get("instrument")
    protocol = base_protocol(candidate.get("protocol"))
    spec = strategy_for_protocol(protocol)
    if (
        not isinstance(instrument, str)
        or instrument not in PAIR_KEYS
        or not spec.paper_hourly
        or protocol != spec.hourly
        or candidate.get("simulator") != MODEL_VERSION
        or candidate.get("cost_model_version") != ExecutionCosts.version
    ):
        raise ValueError("This candidate is unsupported by the hourly Kraken paper runner")
    rules = parse_rules(candidate["rules"])
    if candidate["protocol"] != protocol_version(False, spec is MOVING, rules):
        raise ValueError("The paper candidate protocol does not match its validation rules")

    uri = ledger.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as database:
        row = database.execute(
            "SELECT report FROM evaluations WHERE id = ? AND instrument = ?",
            (evaluation_id, instrument),
        ).fetchone()
    if row is None:
        raise ValueError("Evaluation receipt not found in the operator ledger")
    receipt = json.loads(row[0])
    if not isinstance(receipt, dict):
        raise ValueError("Invalid evaluation receipt")
    basis = {
        key: receipt[key]
        for key in ("schema_version", "candidate_id", "data_sha256", "source_format")
    }
    if (
        receipt.get("accepted") is not True
        or receipt.get("source_format") not in ("kraken-ohlcvt", "kraken-ohlc-rest")
        or receipt.get("source_experiment_id") != experiment_id
        or receipt.get("candidate_id") != candidate_id
        or receipt.get("evaluation_id") != evaluation_id
        or digest(basis) != evaluation_id
    ):
        raise ValueError("The evaluation receipt does not accept this exact candidate")
    cutoff = datetime.fromisoformat(candidate["research_closed_at"])
    first = datetime.fromisoformat(receipt["first_opened_at"])
    if first.utcoffset() is None or cutoff.utcoffset() is None or first < cutoff:
        raise ValueError("Evaluation receipt overlaps the research period")

    parameters = validate_parameters(
        candidate["parameters"],
        spec.identifier,
    )
    if candidate.get("strategy_version") != parameters.strategy.version:
        raise ValueError("Candidate strategy version does not match the paper runner")
    if (
        not max_notional.is_finite()
        or not max_loss.is_finite()
        or not Decimal(0) < max_notional <= parameters.initial_cash
        or not Decimal(0) < max_loss < parameters.initial_cash
    ):
        raise ValueError("Paper risk limits must fit the candidate's initial cash")
    strategy: dict[str, object]
    if isinstance(parameters.strategy, MovingAverage):
        fast, slow = parameters.strategy.fast_period, parameters.strategy.slow_period
        if slow > PAPER_MAX_LOOKBACK:
            raise ValueError("Candidate exceeds the paper feed lookback")
        strategy = {"moving_average": {"fast_period": fast, "slow_period": slow}}
    else:
        assert isinstance(parameters.strategy, CloseThreshold)
        strategy = {"threshold": parameters.strategy.threshold}
    return {
        "instrument": instrument,
        **strategy,
        "initial_cash": parameters.initial_cash,
        "order_quantity": parameters.order_quantity,
        "costs": candidate["parameters"]["costs"],
        "max_notional": max_notional,
        "max_loss": max_loss,
        "research_evidence": {
            "candidate_id": candidate_id,
            "evaluation_id": evaluation_id,
            "source_experiment_id": experiment_id,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare a paused paper configuration from evidence"
    )
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--evaluation-id", required=True)
    parser.add_argument("--max-notional", required=True)
    parser.add_argument("--max-loss", required=True)
    args = parser.parse_args()
    try:
        configuration = prepare(
            json.loads(args.candidate.read_bytes()),
            args.ledger,
            args.evaluation_id,
            Decimal(args.max_notional),
            Decimal(args.max_loss),
        )
    except (OSError, ValueError, DecimalException, KeyError, TypeError, sqlite3.Error) as error:
        print(encode_json({"error": str(error)}), file=sys.stderr)
        return 2
    print(encode_json(configuration))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
