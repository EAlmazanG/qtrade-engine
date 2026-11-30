from datetime import date
from decimal import Decimal
from unittest import TestCase

from qtrade_engine.equity_ledger import Dividend, EquityLedger, Split


class EquityLedgerTest(TestCase):
    def test_split_ex_date_and_payment_preserve_net_accounting(self) -> None:
        first = EquityLedger(Decimal("1000")).open_session(date(2025, 3, 10))
        bought = first.trade("buy", Decimal(4), Decimal("100"), Decimal("1"))
        split = bought.open_session(date(2025, 3, 11), split=Split(2, 1))
        self.assertEqual((split.cash, split.shares), (Decimal("599"), Decimal(8)))
        self.assertEqual(bought.market_value(Decimal(100)), split.market_value(Decimal(50)))
        dividend = Dividend(
            "fixture-dividend", date(2025, 3, 12), date(2025, 3, 15), Decimal("0.50")
        )
        entitled = split.open_session(date(2025, 3, 12), dividends=(dividend,))
        sold = entitled.trade("sell", Decimal(8), Decimal("49.50"), Decimal("1"))
        self.assertEqual((sold.cash, sold.shares), (Decimal("994"), Decimal(0)))
        self.assertEqual(sold.market_value(Decimal("49.50")), Decimal("998"))
        paid = sold.open_session(date(2025, 3, 17))
        self.assertEqual(paid.cash, Decimal("998"))
        self.assertEqual(paid.receivables, ())

    def test_buying_on_ex_date_creates_no_entitlement(self) -> None:
        day = date(2025, 3, 12)
        dividend = Dividend("fixture-dividend", day, day, Decimal("0.50"))
        opened = EquityLedger(Decimal(100)).open_session(day, dividends=(dividend,))
        bought = opened.trade("buy", Decimal(1), Decimal("49.50"), Decimal(0))
        self.assertEqual(bought.market_value(Decimal("49.50")), Decimal(100))
        with self.assertRaisesRegex(ValueError, "chronological"):
            bought.open_session(day, dividends=(dividend,))

    def test_fractional_split_and_duplicate_action_fail_closed(self) -> None:
        held = EquityLedger(Decimal(100), Decimal(1)).open_session(date(2025, 3, 10))
        following = date(2025, 3, 11)
        with self.assertRaisesRegex(ValueError, "cash-in-lieu"):
            held.open_session(following, split=Split(1, 2))
        dividend = Dividend("fixture-dividend", following, following, Decimal(1))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            held.open_session(following, dividends=(dividend, dividend))
