import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal

from qtrade_engine.backtest import Candle

SourceFormat = Literal["kraken-ohlcvt", "kraken-ohlc-rest"]
PAPER_MAX_LOOKBACK = 719
HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class KrakenInstrument:
    symbol: str
    aliases: tuple[str, ...]


INSTRUMENTS = {
    "BTC/EUR": KrakenInstrument("XBTEUR", ("XXBTZEUR", "BTCEUR", "BTC/EUR")),
    "ETH/EUR": KrakenInstrument("ETHEUR", ("XETHZEUR", "ETH/EUR")),
    "SOL/EUR": KrakenInstrument("SOLEUR", ("SOL/EUR",)),
}
PAIR_KEYS = {name: (entry.symbol, *entry.aliases) for name, entry in INSTRUMENTS.items()}


@dataclass(frozen=True)
class Dataset:
    candles: tuple[Candle, ...]
    skipped_open_candles: int


def load_hourly(raw: bytes, instrument: str, source_format: SourceFormat) -> Dataset:
    pair_keys = PAIR_KEYS.get(instrument)
    if pair_keys is None:
        raise ValueError(f"Unsupported Kraken instrument: {instrument}")

    if source_format == "kraken-ohlcvt":
        rows: list[object] = list(csv.reader(raw.decode("utf-8-sig").splitlines(), strict=True))
        skipped = 0
    elif source_format == "kraken-ohlc-rest":
        rows = _rest_rows(raw, pair_keys)
        skipped = 1
    else:
        raise ValueError(f"Unsupported historical source format: {source_format}")

    candles: list[Candle] = []
    for index, row in enumerate(rows, start=1):
        try:
            candle = _candle(row, source_format)
        except (InvalidOperation, ValueError, OverflowError, OSError) as error:
            raise ValueError(f"Invalid candle at row {index}: {error}") from error
        if candles and candle.opened_at != candles[-1].closed_at:
            if candle.opened_at < candles[-1].closed_at:
                raise ValueError(f"Duplicate or out-of-order candle at row {index}")
            raise ValueError(f"Missing hourly candle before row {index}")
        candles.append(candle)

    if skipped:
        candles.pop()
    if not candles:
        raise ValueError("The dataset must contain at least one closed candle")
    return Dataset(tuple(candles), skipped)


def read_archive_interval(raw: bytes, start: datetime, end: datetime) -> dict[datetime, str]:
    candles: dict[datetime, str] = {}
    previous = None
    for index, line in enumerate(raw.decode("utf-8-sig").splitlines(), start=1):
        try:
            row = next(csv.reader([line], strict=True))
            if not row:
                raise ValueError("Expected a candle row")
            opened_at = datetime.fromtimestamp(_integer(row[0]), UTC)
            if not start <= opened_at < end:
                continue
            _candle(row, "kraken-ohlcvt")
            if previous is not None and opened_at <= previous:
                raise ValueError("Duplicate or out-of-order candle")
        except (csv.Error, InvalidOperation, ValueError, OverflowError, OSError) as error:
            raise ValueError(f"Invalid candle at row {index}: {error}") from error
        candles[opened_at] = line
        previous = opened_at
    return candles


def _rest_rows(raw: bytes, pair_keys: tuple[str, ...]) -> list[object]:
    payload: object = json.loads(raw, parse_float=Decimal)
    if not isinstance(payload, dict) or payload.get("error") != []:
        raise ValueError("Kraken returned an invalid or unsuccessful response")
    result: object = payload.get("result")
    if not isinstance(result, dict):
        raise ValueError("Kraken response is missing its OHLC result")
    if _integer(result.get("last")) < 0:
        raise ValueError("Kraken response has an invalid OHLC cursor")
    keys = set(result) - {"last"}
    if len(keys) != 1 or not keys.issubset(pair_keys):
        raise ValueError("Kraken response does not match the requested instrument")
    rows: object = result[keys.pop()]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Kraken OHLC result must contain candle rows")
    return list(rows)


def closed_rest_history(raw: bytes, instrument: str) -> tuple[tuple[Candle, int], ...]:
    dataset = load_hourly(raw, instrument, "kraken-ohlc-rest")
    rows = _rest_rows(raw, PAIR_KEYS[instrument])
    observations = []
    for candle, row in zip(dataset.candles, rows[:-1], strict=True):
        assert isinstance(row, list)
        count = _integer(row[-1])
        if count == 0 or candle.volume == 0:
            raise ValueError(f"No observed trades at {candle.opened_at.isoformat()}")
        observations.append((candle, count))
    return tuple(observations)


def _candle(row: object, source_format: SourceFormat) -> Candle:
    rest = source_format == "kraken-ohlc-rest"
    if not isinstance(row, list) or len(row) != (8 if rest else 7):
        raise ValueError("Unexpected OHLC row format")
    opened_at = datetime.fromtimestamp(_integer(row[0]), UTC)
    if opened_at.minute or opened_at.second:
        raise ValueError("Candle must start on a UTC hour boundary")
    trades = _integer(row[-1])
    if trades < 0:
        raise ValueError("Number of trades must be non-negative")
    return Candle(
        opened_at,
        opened_at + HOUR,
        _decimal(row[1]),
        _decimal(row[2]),
        _decimal(row[3]),
        _decimal(row[4]),
        _decimal(row[6 if rest else 5]),
    )


def _integer(value: object) -> int:
    if type(value) is int:
        return value
    if isinstance(value, str):
        return int(value)
    raise ValueError("Expected an integer")


def _decimal(value: object) -> Decimal:
    if isinstance(value, (str, Decimal)) or type(value) is int:
        return Decimal(value)
    raise ValueError("Expected a decimal number")


@dataclass(frozen=True)
class TradingRules:
    symbol: str
    tick_size: Decimal
    lot_decimals: int
    min_quantity: Decimal
    min_notional: Decimal


def read_trading_rules(raw: bytes, instrument: str) -> TradingRules:
    payload: object = json.loads(raw, parse_float=Decimal)
    if not isinstance(payload, dict) or payload.get("error") != []:
        raise ValueError("Kraken returned an unsuccessful AssetPairs response")
    result: object = payload.get("result")
    if not isinstance(result, dict):
        raise ValueError("Kraken response is missing its AssetPairs result")
    matches = [result[name] for name in PAIR_KEYS[instrument] if name in result]
    if len(matches) != 1 or not isinstance(matches[0], dict):
        raise ValueError("AssetPairs response does not unambiguously identify the instrument")
    pair = matches[0]
    symbol = pair.get("altname")
    if not isinstance(symbol, str) or not symbol.isascii() or not symbol.isalnum():
        raise ValueError("AssetPairs response has an invalid trading symbol")
    lot_decimals = _integer(pair.get("lot_decimals"))
    if not 0 <= lot_decimals <= 18 or _integer(pair.get("lot_multiplier")) != 1:
        raise ValueError("Unsupported Kraken lot precision or multiplier")
    tick, quantity, notional = (
        _decimal(pair.get(field)) for field in ("tick_size", "ordermin", "costmin")
    )
    if any(not value.is_finite() or value <= 0 for value in (tick, quantity, notional)):
        raise ValueError("Kraken trading limits must be finite and positive")
    return TradingRules(symbol, tick, lot_decimals, quantity, notional)
