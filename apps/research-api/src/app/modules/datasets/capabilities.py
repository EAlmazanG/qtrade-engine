from typing import get_args

from qtrade_adapters.kraken import PAIR_KEYS, PAPER_MAX_LOOKBACK, SourceFormat
from qtrade_research.backtest import EQUITY_DAILY_FORMAT, EQUITY_FORMAT, EQUITY_SERIES_FORMAT
from qtrade_research.pattern_archive import PATTERN_FORMATS
from qtrade_research.strategy_schema import STRATEGIES

from app.modules.datasets.model import FeeMarket


def capabilities() -> dict[str, object]:
    strategies = STRATEGIES.values()
    paper = [item.identifier for item in strategies if item.paper_hourly]
    groups: tuple[tuple[str, str, tuple[str, ...], list[str], list[FeeMarket]], ...] = (
        ("Kraken spot", "1h", get_args(SourceFormat), sorted(PAIR_KEYS), ["spot-EUR"]),
        ("US equity sessions", "1m", (EQUITY_FORMAT, EQUITY_SERIES_FORMAT), [], ["us"]),
        ("US equity sessions", "1d", (EQUITY_DAILY_FORMAT,), [], ["us"]),
        (
            "Spot archives",
            "1h · 1d",
            ("pattern-hourly", "pattern-spot-daily"),
            [],
            ["spot-EUR", "spot-USD"],
        ),
        ("US market archives", "1m · 1d", ("pattern-minute", "pattern-daily"), [], ["us"]),
    )
    return {
        "version": 1,
        "strategies": [
            {"id": item.identifier, "name": item.name, "version": item.version}
            for item in strategies
        ],
        "fee_markets": get_args(FeeMarket),
        "paper_max_lookback": PAPER_MAX_LOOKBACK,
        "positions": ["flat", "long"],
        "histories": [
            {
                "name": name,
                "timeframe": timeframe,
                "formats": formats,
                "instruments": instruments,
                "fee_markets": markets,
                "patterns": True,
                "backtests": list(STRATEGIES) if formats[0] not in PATTERN_FORMATS else [],
                "experiments": list(STRATEGIES) if formats[0] not in PATTERN_FORMATS else [],
                "paper": paper if formats[0] in get_args(SourceFormat) else [],
            }
            for name, timeframe, formats, instruments, markets in groups
        ],
    }
