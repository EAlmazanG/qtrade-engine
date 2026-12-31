from collections.abc import Iterator
from decimal import Decimal
from functools import lru_cache
from itertools import batched

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    EquitySourceFormat,
    load_equity_history,
)
from sqlalchemy.orm import Session

from app.modules.datasets.model import DatasetRecord
from app.modules.datasets.storage import Prices, hourly_prices, read_equity_bundle


@lru_cache(maxsize=1)
def _equity_prices(
    raw: bytes, instrument: str, fmt: EquitySourceFormat
) -> tuple[tuple[Prices, ...], tuple[tuple[int, Decimal], ...]]:
    prices: list[Prices] = []
    splits = []
    for session in load_equity_history(raw, instrument, fmt):
        if session.split:
            factor = Decimal(session.split.old_shares) / session.split.new_shares
            splits.append((len(prices), factor))
        prices.extend((b.opening, b.high, b.low, b.closing) for b in session.candles)
    return tuple(prices), tuple(splits)


def _adjusted(
    prices: tuple[Prices, ...], start: int, stop: int, ratios: dict[int, Decimal]
) -> Iterator[Prices]:
    factor = Decimal(1)
    factors = {}
    for index, ratio in reversed(ratios.items()):
        factors[index] = factor
        factor *= ratio
    for index in range(start, stop):
        factor = factors.get(index, factor)
        opening, high, low, closing = prices[index]
        yield opening * factor, high * factor, low * factor, closing * factor


def chart(
    database: Session, source: DatasetRecord, start: int, stop: int, adjusted: bool
) -> dict[str, object]:
    ratios: dict[int, Decimal] = {}
    fmt = source.replay_format
    if fmt == EQUITY_FORMAT or fmt == EQUITY_SERIES_FORMAT or fmt == EQUITY_DAILY_FORMAT:
        prices, splits = _equity_prices(
            read_equity_bundle(database, source), source.instrument, fmt
        )
        if len(prices) != source.candle_count:
            raise ValueError("Bar count changed")
        ratios = {index: ratio for index, ratio in splits if start <= index < stop}
        stream = (
            _adjusted(prices, start, stop, ratios)
            if adjusted and ratios
            else iter(prices[start:stop])
        )
    else:
        stream = hourly_prices(database, source, start, stop)

    step = (stop - start + 359) // 360
    rows = []
    for group in batched(stream, step):
        extrema = group[::-1] if adjusted and ratios else group
        row = (group[0][0], max(x[1] for x in extrema), min(x[2] for x in extrema), group[-1][3])
        rows.append(tuple(map(str, row)))
    result: dict[str, object] = {
        "start": start,
        "stop": stop,
        "step": step,
        "items": rows,
        "splits": list(ratios),
    }
    if adjusted:
        result["adjustments"] = [
            {"index": index, "factor": str(ratio)} for index, ratio in ratios.items()
        ]
    return result
