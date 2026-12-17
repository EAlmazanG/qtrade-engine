from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest import TestCase
from zipfile import ZipFile

from qtrade_adapters.equities import Session
from qtrade_research.lean_equity_execution_profile import profile

OPENED = datetime(2014, 6, 5, 13, 30, tzinfo=UTC)
SESSION = Session(date(2014, 6, 5), OPENED, OPENED + timedelta(minutes=4))


def _zip(kind: str, rows: list[str]) -> bytes:
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr(f"20140605_aapl_minute_{kind}.csv", "\n".join(rows))
    return output.getvalue()


class LeanEquityOpeningTest(TestCase):
    def test_comparison_exposes_absent_one_sided_and_crossed_quotes(self) -> None:
        trades = _zip(
            "trade",
            [
                f"{34200000 + minute * 60000},1000000,1000000,1000000,1000000,1"
                for minute in range(4)
            ],
        )
        quotes = _zip(
            "quote",
            [
                "34200000,1000100,1000100,1000100,1000100,5,1000200,1000200,1000200,1000200,5",
                "34260000,0,0,0,0,0,1000200,1000200,1000200,1000200,5",
                "34320000,1000300,1000300,1000300,1000300,5,1000200,1000200,1000200,1000200,5",
            ],
        )
        report = profile(trades, quotes, "AAPL", SESSION)
        self.assertEqual(report["paired_quote_minutes"], 1)
        self.assertEqual(report["trade_open_outside_quote"], [OPENED])
        self.assertEqual(report["incomplete_quotes"], [OPENED + timedelta(minutes=1)])
        self.assertEqual(report["crossed_quotes"], [OPENED + timedelta(minutes=2)])
        self.assertEqual(report["missing_quotes"], [OPENED + timedelta(minutes=3)])
        self.assertEqual(report["buy_from_trade_open"]["median_bps"], Decimal(2))
        self.assertEqual(report["sell_from_trade_open"]["median_bps"], Decimal(-1))
