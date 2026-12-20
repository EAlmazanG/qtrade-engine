import csv
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO, TextIOWrapper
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


@dataclass(frozen=True)
class TradeHour:
    candle: Candle
    count: int

    @property
    def has_trades(self) -> bool:
        return self.count > 0 and self.candle.volume > 0


def load_hourly(raw: bytes, instrument: str, source_format: SourceFormat) -> Dataset:
    hours = _closed_hours(raw, instrument, source_format)
    return Dataset(tuple(hour.candle for hour in hours), int(source_format == "kraken-ohlc-rest"))


def closed_hours(raw: bytes, instrument: str, source_format: SourceFormat) -> tuple[TradeHour, ...]:
    return tuple(_closed_hours(raw, instrument, source_format))


def _closed_hours(raw: bytes, instrument: str, source_format: SourceFormat) -> Iterator[TradeHour]:
    if instrument not in PAIR_KEYS:
        raise ValueError(f"Unsupported Kraken instrument: {instrument}")
    if source_format == "kraken-ohlc-rest":
        yield from _require_trades(read_rest_hours(raw, instrument)[:-1])
        return
    if source_format != "kraken-ohlcvt":
        raise ValueError(f"Unsupported historical source format: {source_format}")
    with TextIOWrapper(BytesIO(raw), encoding="utf-8-sig", newline="") as stream:
        yield from _require_trades(_parse_hours(csv.reader(stream, strict=True), source_format))


def _require_trades(hours: Iterable[TradeHour]) -> Iterator[TradeHour]:
    for hour in hours:
        if not hour.has_trades:
            raise ValueError(f"No observed trades at {hour.candle.opened_at.isoformat()}")
        yield hour


def _parse_hours(rows: Iterable[object], source_format: SourceFormat) -> Iterator[TradeHour]:
    previous: datetime | None = None
    for index, row in enumerate(rows, start=1):
        try:
            hour = _trade_hour(row, source_format)
        except (InvalidOperation, ValueError, OverflowError, OSError) as error:
            raise ValueError(f"Invalid candle at row {index}: {error}") from error
        candle = hour.candle
        if previous is not None and candle.opened_at != previous:
            if candle.opened_at < previous:
                raise ValueError(f"Duplicate or out-of-order candle at row {index}")
            raise ValueError(f"Missing hourly candle before row {index}")
        previous = candle.closed_at
        yield hour
    if previous is None:
        raise ValueError("The dataset must contain at least one closed candle")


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
            if not _trade_hour(row, "kraken-ohlcvt").has_trades:
                raise ValueError("No observed trades in archive row")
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


def read_rest_hours(raw: bytes, instrument: str) -> tuple[TradeHour, ...]:
    pair_keys = PAIR_KEYS.get(instrument)
    if pair_keys is None:
        raise ValueError(f"Unsupported Kraken instrument: {instrument}")
    hours = tuple(_parse_hours(_rest_rows(raw, pair_keys), "kraken-ohlc-rest"))
    if len(hours) < 2:
        raise ValueError("The dataset must contain at least one closed candle")
    return hours


def closed_rest_history(raw: bytes, instrument: str) -> tuple[tuple[Candle, int], ...]:
    return tuple(
        (hour.candle, hour.count) for hour in _require_trades(read_rest_hours(raw, instrument)[:-1])
    )


def _trade_hour(row: object, source_format: SourceFormat) -> TradeHour:
    rest = source_format == "kraken-ohlc-rest"
    if not isinstance(row, list) or len(row) != (8 if rest else 7):
        raise ValueError("Unexpected OHLC row format")
    opened_at = datetime.fromtimestamp(_integer(row[0]), UTC)
    if opened_at.minute or opened_at.second:
        raise ValueError("Candle must start on a UTC hour boundary")
    trades = _integer(row[-1])
    if trades < 0:
        raise ValueError("Number of trades must be non-negative")
    candle = Candle(
        opened_at,
        opened_at + HOUR,
        _decimal(row[1]),
        _decimal(row[2]),
        _decimal(row[3]),
        _decimal(row[4]),
        _decimal(row[6 if rest else 5]),
    )
    return TradeHour(candle, trades)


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
