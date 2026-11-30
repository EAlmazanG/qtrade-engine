import re
from dataclasses import asdict
from datetime import datetime
from decimal import Context, Decimal, localcontext
from hashlib import sha256

from qtrade_adapters.kraken import PAIR_KEYS, SourceFormat, load_hourly
from qtrade_engine.backtest import CloseThreshold, ExecutionCosts

from qtrade_research.backtest import MODEL_VERSION, validate_parameters
from qtrade_research.experiment import PROTOCOL, CandleWindow, Trial, digest, score
from qtrade_research.experiment_metrics import BuyAndHold
from qtrade_research.experiment_spec import CostScenario


def freeze_candidate(report: object) -> dict[str, object]:
    if not isinstance(report, dict) or report.get("schema_version") != 1:
        raise ValueError("Expected an experiment report with schema version 1")
    identity = report.get("identity")
    if not isinstance(identity, dict) or digest(identity) != report.get("experiment_id"):
        raise ValueError("Experiment identity does not match the report")
    selected = report.get("proposed_threshold")
    if not isinstance(selected, str):
        raise ValueError("This experiment did not qualify a candidate")
    spec = identity["specification"]
    parameters = spec["parameters"]
    proposal = {
        "source_experiment_id": report["experiment_id"],
        "source_report_sha256": digest(report),
        "research_closed_at": report["research_closed_at"],
        "instrument": identity["instrument"],
        "protocol": identity["protocol"],
        "simulator": identity["simulator"],
        "strategy_version": identity["strategy_version"],
        "cost_model_version": identity["cost_model_version"],
        "benchmark_version": identity["benchmark_version"],
        "parameters": {
            "threshold": selected,
            "initial_cash": parameters["initial_cash"],
            "order_quantity": parameters["order_quantity"],
            "costs": parameters["costs"],
        },
        "rules": spec["rules"],
        "stress": spec["stress"],
    }
    return {"candidate_id": digest(proposal), "candidate": proposal}


def evaluate_final(raw: bytes, source_format: SourceFormat, frozen: object) -> dict[str, object]:
    if not isinstance(frozen, dict) or not isinstance(frozen.get("candidate"), dict):
        raise ValueError("Expected a frozen candidate")
    candidate = frozen["candidate"]
    if frozen.get("candidate_id") != digest(candidate):
        raise ValueError("Frozen candidate identity does not match")
    expected = (
        PROTOCOL,
        MODEL_VERSION,
        CloseThreshold.version,
        ExecutionCosts.version,
        BuyAndHold.version,
    )
    versions = tuple(
        candidate.get(field)
        for field in (
            "protocol",
            "simulator",
            "strategy_version",
            "cost_model_version",
            "benchmark_version",
        )
    )
    if versions != expected:
        raise ValueError("Frozen candidate requires a different model or strategy version")
    exp_id = candidate.get("source_experiment_id")
    if not isinstance(exp_id, str) or not re.fullmatch("[a-f0-9]{64}", exp_id):
        raise ValueError("Frozen candidate must reference its source experiment")
    instrument = candidate.get("instrument")
    if not isinstance(instrument, str) or instrument not in PAIR_KEYS:
        raise ValueError("Unsupported instrument in frozen candidate")
    closed_at = datetime.fromisoformat(candidate["research_closed_at"])
    if closed_at.utcoffset() is None:
        raise ValueError("Research cutoff must include a timezone")
    candles = load_hourly(raw, instrument, source_format).candles
    if len(candles) < 2 or candles[0].opened_at < closed_at:
        raise ValueError("Final sample must contain at least two bars after the research cutoff")
    parameters = validate_parameters(candidate["parameters"])
    assert isinstance(parameters.strategy, CloseThreshold)
    threshold = parameters.strategy.threshold
    data_id = sha256(raw).hexdigest()
    basis = {
        "schema_version": 1,
        "candidate_id": frozen["candidate_id"],
        "data_sha256": data_id,
        "source_format": source_format,
    }
    window = CandleWindow((), candles, data_id)
    base = CostScenario("base", Decimal(1))
    stress: list[dict[str, object]] = []
    rules = candidate["rules"]
    with localcontext(Context(prec=34)):
        strategy = score(window, parameters, threshold, base)
        benchmark = score(window, parameters, None, base)
        metrics = strategy.metrics
        accepted = bool(
            _meets_rules(strategy, rules)
            and metrics is not None
            and benchmark.status == "completed"
            and benchmark.metrics is not None
            and metrics.net_return > max(benchmark.metrics.net_return, Decimal(0))
        )
        for settings in candidate["stress"]:
            scenario = CostScenario(settings["name"], Decimal(settings["multiplier"]))
            stressed = score(window, parameters, threshold, scenario)
            baseline = score(window, parameters, None, scenario)
            stress.append(
                {
                    "scenario": scenario.name,
                    "strategy": asdict(stressed),
                    "benchmark": asdict(baseline),
                }
            )
            accepted &= _meets_rules(stressed, rules) and baseline.status == "completed"
    return {
        **basis,
        "evaluation_id": digest(basis),
        "source_experiment_id": exp_id,
        "instrument": instrument,
        "first_opened_at": candles[0].opened_at,
        "last_closed_at": candles[-1].closed_at,
        "candle_count": len(candles),
        "accepted": accepted,
        "strategy": asdict(strategy),
        "benchmark": asdict(benchmark),
        "stress": stress,
    }


def _meets_rules(trial: Trial, rules: dict[str, str | int]) -> bool:
    metrics = trial.metrics
    return (
        metrics is not None
        and metrics.fills >= int(rules["minimum_fills"])
        and metrics.max_drawdown <= Decimal(rules["maximum_drawdown"])
        and metrics.rejected_orders == 0
        and metrics.net_return > 0
    )
