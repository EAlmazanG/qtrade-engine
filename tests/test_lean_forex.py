from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from unittest import TestCase
from zipfile import ZipFile

from qtrade_adapters.lean_forex import parse_hourly_forex_quotes
from qtrade_research.lean_forex_profile import profile

QUOTE = ",1.00,1.10,0.99,1.01,0,1.02,1.12,1.01,1.03,0\n"


def _archive(rows: str) -> bytes:
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("eurusd.csv", rows)
    return output.getvalue()


class LeanForexQuoteTest(TestCase):
    def test_profile_preserves_bid_ask_and_calendar_gaps(self) -> None:
        raw = _archive("20260101 00:00" + QUOTE + "20260101 02:00" + QUOTE)
        first, _ = parse_hourly_forex_quotes(raw, "EUR/USD")
        self.assertEqual(first.opened_at, datetime(2026, 1, 1, tzinfo=UTC))
        self.assertEqual(first.ask.opening - first.bid.opening, Decimal("0.02"))
        report = profile(raw, "EUR/USD")
        self.assertEqual(report["observed_hours"], 2)
        self.assertEqual(report["unobserved_calendar_hours"], 1)
        self.assertEqual(report["positive_size_on_both_sides_hours"], 0)
        self.assertEqual(report["median_opening_spread_bps"], Decimal(400) / Decimal("2.02"))

    def test_rejects_mismatched_pairs_and_invalid_quotes(self) -> None:
        raw = _archive("20260101 00:00" + QUOTE)
        with self.assertRaisesRegex(ValueError, "selected pair"):
            parse_hourly_forex_quotes(raw, "NZD/USD")
        rows = (
            "20260101 00:30" + QUOTE,
            "20260101 00:00" + QUOTE.replace("1.02,1.12,1.01", "0.995,1.12,0.99"),
            "20260101 00:00" + QUOTE + "20260101 00:00" + QUOTE,
        )
        for malformed in rows:
            with (
                self.subTest(malformed=malformed),
                self.assertRaisesRegex(ValueError, "Invalid LEAN quote"),
            ):
                parse_hourly_forex_quotes(_archive(malformed), "EUR/USD")
