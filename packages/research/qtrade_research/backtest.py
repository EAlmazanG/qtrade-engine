from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal, DecimalException
from hashlib import sha256
from typing import TYPE_CHECKING, Final, Literal

from qtrade_adapters.kraken import Dataset, SourceFormat, load_hourly
from qtrade_engine.backtest import (
    AssessedShareCosts,
    BacktestResult,
    Candle,
    CloseThreshold,
    EquityPoint,
    ExecutionCosts,
    ShareExecutionCosts,
    Strategy,
    run_backtest,
)
from qtrade_engine.equity_replay import EquitySession, replay_equity
from qtrade_engine.moving_average import MAX_AVERAGE_PERIOD, MovingAverage

if TYPE_CHECKING:
    from qtrade_research.alpaca_evidence import SnapshotFeed, SnapshotProvider

SCHEMA_VERSION = 1
MODEL_VERSION = "hourly-next-open-v1"
EQUITY_FORMAT: Final = "us-equity-session"
EQUITY_DAILY_FORMAT: Final = "us-equity-daily"
EQUITY_DAILY_MODEL = "us-equity-daily-next-open-v1"
EQUITY_SERIES_FORMAT: Final = "us-equity-series"
EQUITY_MODEL_VERSION = "us-equity-minute-next-open-v1"
EquitySourceFormat = Literal["us-equity-session", "us-equity-series", "us-equity-daily"]
ResearchSourceFormat = SourceFormat | EquitySourceFormat
StrategyId = Literal["close-threshold", "moving-average"]


@dataclass(frozen=True)
class Parameters:
    strategy: CloseThreshold | MovingAverage
    costs: ExecutionCosts
    initial_cash: Decimal
    order_quantity: Decimal

    def start_strategy(self) -> Strategy:
        if isinstance(self.strategy, MovingAverage):
            return self.strategy.start()
        return self.strategy


@dataclass(frozen=True)
class Manifest:
    model: str
    instrument: str
    dataset_sha256: str
    source_format: ResearchSourceFormat
    bar_interval_minutes: Literal[1, 60, 1440]
    strategy: str
    strategy_version: int
    cost_model_version: int
    parameters: Parameters


@dataclass(frozen=True)
class EquityManifest(Manifest):
    currency: Literal["USD"] = "USD"
    availability_policy: Literal["assumed_at_bar_close"] = "assumed_at_bar_close"


@dataclass(frozen=True)
class Report:
    schema_version: int
    run_id: str
    manifest: Manifest
    candle_count: int
    first_opened_at: datetime
    last_closed_at: datetime
    skipped_open_candles: int
    result: BacktestResult


def parse_parameters(raw: bytes, strategy: StrategyId = "close-threshold") -> Parameters:
    return validate_parameters(json.loads(raw), strategy)


def validate_parameters(value: object, strategy: StrategyId = "close-threshold") -> Parameters:
    strategy_keys = (
        {"fast_period", "slow_period"} if strategy == "moving-average" else {"threshold"}
    )
    payload = _read_object(value, {"initial_cash", "order_quantity", "costs"} | strategy_keys)
    base_cost_fields = {"commission_bps", "minimum_fee", "spread_bps", "slippage_bps"}
    share_cost_fields = {"commission_per_share", "maximum_fee_bps"}
    assessment_fields = {
        "sell_assessment_bps",
        "sell_assessment_per_share",
        "maximum_sell_share_assessment",
    }
    cost_input = payload["costs"]
    assessments = isinstance(cost_input, dict) and bool(cost_input.keys() & assessment_fields)
    per_share = assessments or (
        isinstance(cost_input, dict) and bool(cost_input.keys() & share_cost_fields)
    )
    expected_costs = base_cost_fields | (share_cost_fields if per_share else set())
    costs = _read_object(
        cost_input, expected_costs | assessment_fields if assessments else expected_costs
    )
    initial_cash = _number(payload["initial_cash"], "initial_cash", positive=True)
    order_quantity = _number(payload["order_quantity"], "order_quantity", positive=True)
    model: CloseThreshold | MovingAverage
    if strategy == "moving-average":
        fast = _period(payload["fast_period"], "fast_period")
        slow = _period(payload["slow_period"], "slow_period")
        if fast >= slow:
            raise ParameterValidationError("slow_period", "Slow period must exceed fast period")
        model = MovingAverage(fast, slow)
    else:
        model = CloseThreshold(_number(payload["threshold"], "threshold", positive=True))
    commission = _number(costs["commission_bps"], "costs.commission_bps")
    minimum = _number(costs["minimum_fee"], "costs.minimum_fee")
    spread = _number(costs["spread_bps"], "costs.spread_bps")
    slippage = _number(costs["slippage_bps"], "costs.slippage_bps")
    execution: ExecutionCosts
    try:
        execution = ExecutionCosts(commission, minimum, spread, slippage)
    except (ValueError, DecimalException) as error:
        raise ParameterValidationError(
            "costs.spread_bps", "Half-spread plus slippage must be below 10,000 basis points"
        ) from error
    if per_share:
        if commission:
            raise ParameterValidationError(
                "costs.commission_bps", "Use zero bps with per-share fees"
            )
        share_fee = _number(costs["commission_per_share"], "costs.commission_per_share")
        maximum_fee = _number(costs["maximum_fee_bps"], "costs.maximum_fee_bps")
        if assessments:
            execution = AssessedShareCosts(
                commission,
                minimum,
                spread,
                slippage,
                share_fee,
                maximum_fee,
                _number(costs["sell_assessment_bps"], "costs.sell_assessment_bps"),
                _number(costs["sell_assessment_per_share"], "costs.sell_assessment_per_share"),
                _number(
                    costs["maximum_sell_share_assessment"], "costs.maximum_sell_share_assessment"
                ),
            )
            return Parameters(model, execution, initial_cash, order_quantity)
        execution = ShareExecutionCosts(
            commission, minimum, spread, slippage, share_fee, maximum_fee
        )
    return Parameters(model, execution, initial_cash, order_quantity)


def run_historical(
    raw: bytes, instrument: str, source_format: ResearchSourceFormat, parameters: Parameters
) -> Report:
    manifest = create_manifest(sha256(raw).hexdigest(), instrument, source_format, parameters)
    if (
        source_format == EQUITY_FORMAT
        or source_format == EQUITY_SERIES_FORMAT
        or source_format == EQUITY_DAILY_FORMAT
    ):
        return run_equity_sessions(load_equity_history(raw, instrument, source_format), manifest)
    return run_normalized(load_hourly(raw, instrument, source_format), manifest)


def run_normalized(dataset: Dataset, manifest: Manifest) -> Report:
    parameters = manifest.parameters
    result = run_backtest(
        dataset.candles,
        parameters.start_strategy(),
        parameters.costs,
        initial_cash=parameters.initial_cash,
        order_quantity=parameters.order_quantity,
    )
    return Report(
        SCHEMA_VERSION,
        identify_run(manifest),
        manifest,
        len(dataset.candles),
        dataset.candles[0].opened_at,
        dataset.candles[-1].closed_at,
        dataset.skipped_open_candles,
        result,
    )


def load_equity_history(
    raw: bytes, instrument: str, source_format: EquitySourceFormat
) -> tuple[EquitySession, ...]:
    return load_equity_source(raw, instrument, source_format)[0]


def load_equity_source(
    raw: bytes,
    instrument: str,
    source_format: EquitySourceFormat,
) -> tuple[
    tuple[EquitySession, ...],
    SnapshotProvider,
    SnapshotFeed | Literal["lean-us-equity-daily"],
]:
    if source_format == EQUITY_DAILY_FORMAT:
        from qtrade_research.equity_daily import load_equity_daily

        return (
            load_equity_daily(raw, instrument),
            "quantconnect",
            "lean-us-equity-daily",
        )
    if source_format == EQUITY_SERIES_FORMAT:
        from qtrade_research.equity_series import load_equity_series_evidence

        return load_equity_series_evidence(raw, instrument)
    from qtrade_research.equity_snapshot import load_equity_evidence

    session, provider, feed = load_equity_evidence(raw, instrument)
    return (session,), provider, feed


def run_equity_sessions(sessions: tuple[EquitySession, ...], manifest: Manifest) -> Report:
    parameters = manifest.parameters
    result = replay_equity(
        sessions,
        parameters.start_strategy(),
        parameters.costs,
        initial_cash=parameters.initial_cash,
        order_quantity=parameters.order_quantity,
    )
    return Report(
        SCHEMA_VERSION,
        identify_run(manifest),
        manifest,
        sum(len(session.candles) for session in sessions),
        sessions[0].candles[0].opened_at,
        sessions[-1].candles[-1].closed_at,
        0,
        result,
    )


def create_manifest(
    dataset_sha256: str,
    instrument: str,
    source_format: ResearchSourceFormat,
    parameters: Parameters,
) -> Manifest:
    validate_cost_source(parameters, source_format)
    if (
        source_format == EQUITY_FORMAT
        or source_format == EQUITY_SERIES_FORMAT
        or source_format == EQUITY_DAILY_FORMAT
    ):
        if parameters.order_quantity != parameters.order_quantity.to_integral_value():
            raise ParameterValidationError("order_quantity", "Enter a whole-share quantity")
        return EquityManifest(
            EQUITY_DAILY_MODEL if source_format == EQUITY_DAILY_FORMAT else EQUITY_MODEL_VERSION,
            instrument,
            dataset_sha256,
            source_format,
            1440 if source_format == EQUITY_DAILY_FORMAT else 1,
            parameters.strategy.identifier,
            parameters.strategy.version,
            parameters.costs.version,
            parameters,
        )
    return Manifest(
        MODEL_VERSION,
        instrument,
        dataset_sha256,
        source_format,
        60,
        parameters.strategy.identifier,
        parameters.strategy.version,
        parameters.costs.version,
        parameters,
    )


def validate_cost_source(parameters: Parameters, source_format: ResearchSourceFormat) -> None:
    if isinstance(parameters.costs, ShareExecutionCosts) and source_format not in (
        EQUITY_FORMAT,
        EQUITY_SERIES_FORMAT,
        EQUITY_DAILY_FORMAT,
    ):
        raise ParameterValidationError("costs", "Per-share commissions require a US equity archive")


def identify_run(manifest: Manifest) -> str:
    return sha256(
        encode_json({"schema_version": SCHEMA_VERSION, **asdict(manifest)}).encode()
    ).hexdigest()


def encode_json(value: object) -> str:
    return json.dumps(value, default=_encode_value, sort_keys=True, separators=(",", ":"))


def _encode_value(value: object) -> object:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if type(value) is Candle:
        return {
            "opened_at": value.opened_at.isoformat(),
            "closed_at": value.closed_at.isoformat(),
            "opening": str(value.opening),
            "high": str(value.high),
            "low": str(value.low),
            "closing": str(value.closing),
            "volume": str(value.volume),
        }
    if type(value) is EquityPoint:
        return {"closed_at": value.closed_at.isoformat(), "net_equity": str(value.net_equity)}
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    raise TypeError(f"Unsupported report value: {type(value).__name__}")


def _read_object(value: object, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != keys:
        raise ValueError(f"Expected configuration fields: {', '.join(sorted(keys))}")
    return {key: value[key] for key in keys}


class ParameterValidationError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)


def _number(value: object, name: str, *, positive: bool = False) -> Decimal:
    if not isinstance(value, str):
        raise ParameterValidationError(name, "Enter a decimal string")
    try:
        number = Decimal(value)
    except DecimalException as error:
        raise ParameterValidationError(name, "Enter a valid decimal") from error
    if not number.is_finite() or number < 0 or (positive and number == 0):
        message = "Enter a positive decimal" if positive else "Enter a non-negative decimal"
        raise ParameterValidationError(name, message)
    return number


def _period(value: object, field: str) -> int:
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 5:
        period = int(value)
        if 1 <= period <= MAX_AVERAGE_PERIOD:
            return period
    raise ParameterValidationError(field, f"Enter a whole number from 1 to {MAX_AVERAGE_PERIOD}")
