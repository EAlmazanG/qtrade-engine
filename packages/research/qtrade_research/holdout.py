from __future__ import annotations

import re
from dataclasses import asdict
from datetime import datetime
from decimal import Context, Decimal, localcontext
from hashlib import sha256

from qtrade_adapters.kraken import PAIR_KEYS, load_hourly
from qtrade_engine.backtest import CloseThreshold
from qtrade_engine.moving_average import MovingAverage

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_DAILY_MODEL,
    EQUITY_FORMAT,
    EQUITY_MODEL_VERSION,
    EQUITY_SERIES_FORMAT,
    MODEL_VERSION,
    ResearchSourceFormat,
    load_equity_source,
    validate_cost_source,
    validate_parameters,
)
from qtrade_research.experiment import (
    DAILY_MOVING_PROTOCOL,
    DAILY_PROTOCOL,
    EQUITY_MOVING_PROTOCOL,
    EQUITY_PROTOCOL,
    MOVING_PROTOCOL,
    CandleWindow,
    Trial,
    Window,
    base_protocol,
    digest,
    equity_window,
    protocol_version,
    run_experiment,
    score,
)
from qtrade_research.experiment_metrics import BuyAndHold
from qtrade_research.experiment_spec import (
    AggregateRules,
    Candidate,
    CostScenario,
    ExperimentSpec,
    Rules,
    parse_rules,
)


def freeze_candidate(
    report: object,
    *,
    research_data: bytes | None = None,
    research_spec: ExperimentSpec | None = None,
) -> dict[str, object]:
    if not isinstance(report, dict) or report.get("schema_version") != 1:
        raise ValueError("Expected an experiment report with schema version 1")
    identity = report.get("identity")
    if not isinstance(identity, dict) or digest(identity) != report.get("experiment_id"):
        raise ValueError("Experiment identity does not match the report")
    spec = identity["specification"]
    protocol = base_protocol(identity["protocol"])
    moving = protocol in (
        MOVING_PROTOCOL,
        EQUITY_MOVING_PROTOCOL,
        DAILY_MOVING_PROTOCOL,
    )
    daily = protocol in (DAILY_PROTOCOL, DAILY_MOVING_PROTOCOL)
    equity = daily or protocol in (EQUITY_PROTOCOL, EQUITY_MOVING_PROTOCOL)
    if identity["protocol"] != protocol_version(
        equity, moving, parse_rules(spec["rules"]), daily=daily
    ):
        raise ValueError("Experiment protocol does not match the candidate rules")
    warmup = {}
    if moving:
        selected = report.get("proposed_periods")
        if not isinstance(selected, dict) or selected not in spec["period_grid"]:
            raise ValueError("This experiment did not qualify a candidate")
        strategy_parameters = {
            "fast_period": str(selected["fast_period"]),
            "slow_period": str(selected["slow_period"]),
        }
        warmup = {"warmup_bars": spec["windows"]["warmup_bars"]}
    else:
        selected = report.get("proposed_threshold")
        if not isinstance(selected, str) or selected not in spec["thresholds"]:
            raise ValueError("This experiment did not qualify a candidate")
        strategy_parameters = {"threshold": selected}
    source_format = identity["source_format"]
    if research_spec is not None:
        if research_data is None or sha256(research_data).hexdigest() != identity["data_sha256"]:
            raise ValueError("Provide the original development data matching the report")
        if digest(asdict(research_spec)) != digest(spec):
            raise ValueError("Development configuration does not match the report")
        reproduced = run_experiment(
            research_data, identity["instrument"], source_format, research_spec
        )
        if digest(asdict(reproduced)) != digest(report):
            raise ValueError("The original development replay does not reproduce this report")

    equity_source = {}
    if equity:
        if daily != (source_format == EQUITY_DAILY_FORMAT):
            raise ValueError("The protocol must match the equity bar cadence")
        if source_format not in (
            EQUITY_FORMAT,
            EQUITY_SERIES_FORMAT,
            EQUITY_DAILY_FORMAT,
        ):
            raise ValueError("Expected an equity research source format")
        if research_data is None or sha256(research_data).hexdigest() != identity["data_sha256"]:
            raise ValueError("Provide the original equity research archive matching the report")
        _, provider, feed = load_equity_source(research_data, identity["instrument"], source_format)
        equity_source = {
            "source_format": source_format,
            "provider": provider,
            "feed": feed,
        }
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
            **strategy_parameters,
            "initial_cash": parameters["initial_cash"],
            "order_quantity": parameters["order_quantity"],
            "costs": parameters["costs"],
        },
        **warmup,
        **equity_source,
        "rules": spec["rules"],
        "stress": spec["stress"],
    }
    return {"candidate_id": digest(proposal), "candidate": proposal}


def evaluate_final(
    raw: bytes, source_format: ResearchSourceFormat, frozen: object
) -> dict[str, object]:
    if not isinstance(frozen, dict) or not isinstance(frozen.get("candidate"), dict):
        raise ValueError("Expected a frozen candidate")
    candidate = frozen["candidate"]
    if frozen.get("candidate_id") != digest(candidate):
        raise ValueError("Frozen candidate identity does not match")
    protocol = candidate.get("protocol")
    moving = base_protocol(protocol) in (
        MOVING_PROTOCOL,
        EQUITY_MOVING_PROTOCOL,
        DAILY_MOVING_PROTOCOL,
    )
    rules = parse_rules(candidate["rules"])
    equity = source_format in (EQUITY_FORMAT, EQUITY_SERIES_FORMAT, EQUITY_DAILY_FORMAT)
    if equity and candidate.get("source_format") != source_format:
        raise ValueError("Final equity data must use the frozen source format")
    parameters = validate_parameters(
        candidate["parameters"], "moving-average" if moving else "close-threshold"
    )
    validate_cost_source(parameters, source_format)
    expected = (
        protocol_version(equity, moving, rules, daily=source_format == EQUITY_DAILY_FORMAT),
        EQUITY_DAILY_MODEL
        if source_format == EQUITY_DAILY_FORMAT
        else EQUITY_MODEL_VERSION
        if equity
        else MODEL_VERSION,
        MovingAverage.version if moving else CloseThreshold.version,
        parameters.costs.version,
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
    if not isinstance(instrument, str) or (not equity and instrument not in PAIR_KEYS):
        raise ValueError("Unsupported instrument in frozen candidate")
    closed_at = datetime.fromisoformat(candidate["research_closed_at"])
    if closed_at.utcoffset() is None:
        raise ValueError("Research cutoff must include a timezone")
    if (
        source_format == EQUITY_FORMAT
        or source_format == EQUITY_SERIES_FORMAT
        or source_format == EQUITY_DAILY_FORMAT
    ):
        if "provider" not in candidate or "feed" not in candidate:
            raise ValueError("Freeze the equity candidate again with its original research archive")
        sessions, provider, feed = load_equity_source(raw, instrument, source_format)
        if (provider, feed) != (candidate["provider"], candidate["feed"]):
            raise ValueError("Final equity data must use the frozen provider and feed")
        candles = tuple(candle for session in sessions for candle in session.candles)
    else:
        sessions = ()
        candles = load_hourly(raw, instrument, source_format).candles
    if len(candles) < 2 or candles[0].opened_at < closed_at:
        raise ValueError("Final sample must contain at least two bars after the research cutoff")
    selected: Candidate
    warmup = 0
    if isinstance(parameters.strategy, MovingAverage):
        warmup = candidate.get("warmup_bars")
        if (
            type(warmup) is not int
            or not parameters.strategy.slow_period - 1 <= warmup <= len(candles) - 2
        ):
            raise ValueError(
                "Final sample must contain the declared warm-up and at least two scored bars"
            )
        selected = parameters.strategy
    else:
        selected = parameters.strategy.threshold
    data_id = sha256(raw).hexdigest()
    basis = {
        "schema_version": 1,
        "candidate_id": frozen["candidate_id"],
        "data_sha256": data_id,
        "source_format": source_format,
    }
    window = (
        equity_window(
            sessions,
            Window(warmup, len(candles), 0),
            daily=source_format == EQUITY_DAILY_FORMAT,
        )
        if sessions
        else CandleWindow(candles[:warmup], candles[warmup:], data_id)
    )
    base = CostScenario("base", Decimal(1))
    stress: list[dict[str, object]] = []
    minimum_sample = rules.final_minimum_bars if isinstance(rules, AggregateRules) else 2
    with localcontext(Context(prec=34)):
        strategy = score(window, parameters, selected, base)
        benchmark = score(window, parameters, None, base)
        metrics = strategy.metrics
        accepted = bool(
            len(window.scored) >= minimum_sample
            and _meets_rules(strategy, rules)
            and metrics is not None
            and benchmark.status == "completed"
            and benchmark.metrics is not None
            and metrics.net_return > max(benchmark.metrics.net_return, Decimal(0))
        )
        for settings in candidate["stress"]:
            scenario = CostScenario(settings["name"], Decimal(settings["multiplier"]))
            stressed = score(window, parameters, selected, scenario)
            baseline = score(window, parameters, None, scenario)
            stress.append(
                {
                    "scenario": scenario.name,
                    "strategy": asdict(stressed),
                    "benchmark": asdict(baseline),
                }
            )
            accepted &= _meets_rules(stressed, rules) and baseline.status == "completed"
            if isinstance(rules, AggregateRules):
                accepted &= (
                    stressed.metrics is not None
                    and baseline.metrics is not None
                    and stressed.metrics.net_return > baseline.metrics.net_return
                )
    return {
        **basis,
        "evaluation_id": digest(basis),
        "source_experiment_id": exp_id,
        "instrument": instrument,
        "first_opened_at": candles[0].opened_at,
        "last_closed_at": candles[-1].closed_at,
        "candle_count": len(candles),
        **(
            {
                "scored_first_opened_at": candles[warmup].opened_at,
                "scored_candle_count": len(candles) - warmup,
            }
            if moving
            else {}
        ),
        "accepted": accepted,
        "strategy": asdict(strategy),
        "benchmark": asdict(benchmark),
        "stress": stress,
    }


def _meets_rules(trial: Trial, rules: Rules) -> bool:
    metrics = trial.metrics
    minimum_fills = (
        rules.final_minimum_fills if isinstance(rules, AggregateRules) else rules.minimum_fills
    )
    return (
        metrics is not None
        and metrics.fills >= minimum_fills
        and metrics.max_drawdown <= rules.maximum_drawdown
        and metrics.rejected_orders == 0
        and metrics.net_return > 0
    )
