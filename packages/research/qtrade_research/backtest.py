import json
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from typing import Literal

from qtrade_adapters.kraken import SourceFormat, load_hourly
from qtrade_engine.backtest import BacktestResult, CloseThreshold, ExecutionCosts, run_backtest

SCHEMA_VERSION = 1
MODEL_VERSION = "hourly-next-open-v1"


@dataclass(frozen=True)
class Parameters:
    strategy: CloseThreshold
    costs: ExecutionCosts
    initial_cash: Decimal
    order_quantity: Decimal


@dataclass(frozen=True)
class Manifest:
    model: str
    instrument: str
    dataset_sha256: str
    source_format: SourceFormat
    bar_interval_minutes: Literal[60]
    strategy: str
    strategy_version: int
    cost_model_version: int
    parameters: Parameters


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


def parse_parameters(raw: bytes) -> Parameters:
    payload = _read_object(
        json.loads(raw),
        {"threshold", "initial_cash", "order_quantity", "costs"},
    )
    costs = _read_object(
        payload["costs"], {"commission_bps", "minimum_fee", "spread_bps", "slippage_bps"}
    )
    initial_cash = _number(payload["initial_cash"], "initial_cash")
    order_quantity = _number(payload["order_quantity"], "order_quantity")
    if initial_cash <= 0 or order_quantity <= 0:
        raise ValueError("Initial cash and order quantity must be positive")
    return Parameters(
        CloseThreshold(_number(payload["threshold"], "threshold")),
        ExecutionCosts(
            _number(costs["commission_bps"], "commission_bps"),
            _number(costs["minimum_fee"], "minimum_fee"),
            _number(costs["spread_bps"], "spread_bps"),
            _number(costs["slippage_bps"], "slippage_bps"),
        ),
        initial_cash,
        order_quantity,
    )


def run_historical(
    raw: bytes, instrument: str, source_format: SourceFormat, parameters: Parameters
) -> Report:
    dataset = load_hourly(raw, instrument, source_format)
    result = run_backtest(
        dataset.candles,
        parameters.strategy,
        parameters.costs,
        initial_cash=parameters.initial_cash,
        order_quantity=parameters.order_quantity,
    )
    manifest = Manifest(
        MODEL_VERSION,
        instrument,
        sha256(raw).hexdigest(),
        source_format,
        60,
        parameters.strategy.identifier,
        parameters.strategy.version,
        parameters.costs.version,
        parameters,
    )
    run_id = sha256(encode_json({"schema_version": SCHEMA_VERSION, **asdict(manifest)}).encode())
    return Report(
        SCHEMA_VERSION,
        run_id.hexdigest(),
        manifest,
        len(dataset.candles),
        dataset.candles[0].opened_at,
        dataset.candles[-1].closed_at,
        dataset.skipped_open_candles,
        result,
    )


def encode_json(value: object) -> str:
    return json.dumps(value, default=_encode_value, sort_keys=True, separators=(",", ":"))


def _encode_value(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported report value: {type(value).__name__}")


def _read_object(value: object, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != keys:
        raise ValueError(f"Expected configuration fields: {', '.join(sorted(keys))}")
    return {key: value[key] for key in keys}


def _number(value: object, name: str) -> Decimal:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a decimal string")
    number = Decimal(value)
    if not number.is_finite():
        raise ValueError(f"{name} must be finite")
    return number
