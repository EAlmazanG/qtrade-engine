import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal

from qtrade_engine.backtest import Candle

SourceFormat = Literal["kraken-ohlcvt", "kraken-ohlc-rest"]
HOUR = timedelta(hours=1)
PAIR_KEYS = {
    "BTC/EUR": ("XXBTZEUR", "XBTEUR", "BTCEUR", "BTC/EUR"),
    "ETH/EUR": ("XETHZEUR", "ETHEUR", "ETH/EUR"),
    "SOL/EUR": ("SOLEUR", "SOL/EUR"),
}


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
