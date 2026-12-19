import argparse
import csv
import sys
from dataclasses import asdict
from decimal import DecimalException
from pathlib import Path
from typing import NoReturn

from qtrade_research.backtest import (
    EQUITY_DAILY_FORMAT,
    EQUITY_FORMAT,
    EQUITY_SERIES_FORMAT,
    encode_json,
    parse_parameters,
    run_historical,
)


class BacktestArguments(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(2, encode_json({"code": "invalid_arguments", "error": message}) + "\n")


def main() -> int:
    parser = BacktestArguments(description="Run a reproducible local OHLC backtest.")
    parser.add_argument("--instrument", required=True)
    parser.add_argument(
        "--source-format",
        choices=(
            "kraken-ohlcvt",
            "kraken-ohlc-rest",
            EQUITY_FORMAT,
            EQUITY_SERIES_FORMAT,
            EQUITY_DAILY_FORMAT,
        ),
        required=True,
    )
    parser.add_argument(
        "--strategy", choices=("close-threshold", "moving-average"), default="close-threshold"
    )
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()

    try:
        report = run_historical(
            args.data.read_bytes(),
            args.instrument,
            args.source_format,
            parse_parameters(args.config.read_bytes(), args.strategy),
        )
    except (OSError, ValueError, DecimalException, csv.Error) as error:
        print(encode_json({"code": "invalid_backtest_input", "error": str(error)}), file=sys.stderr)
        return 2

    print(encode_json(asdict(report)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
