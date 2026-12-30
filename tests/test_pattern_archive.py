import json
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from unittest import TestCase
from zipfile import ZipFile

from qtrade_research.pattern_archive import read_history

DAYS = ["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05"]


def archive(fmt="pattern-daily", omit=None, **changes):
    hours = {}
    rows = []
    for day in DAYS:
        end = "17:00" if day == DAYS[2] else "20:00"
        bounds = [day + "T13:30Z", day + "T" + end + "Z"]
        hours[day] = bounds
        first, stop = [int(datetime.fromisoformat(x).timestamp()) for x in bounds]
        step = 60 if fmt == "pattern-minute" else stop - first
        for stamp in range(first, stop, step):
            rows.append(f"{stamp},{stamp + step},10,12,8,11,30,0\n")
    if omit is not None:
        del rows[omit]
    calendar = json.dumps(
        dict(
            series=dict(
                schema_version=1,
                symbol="TEST",
                calendar_source="synthetic",
                sessions=DAYS,
                corporate_actions=dict(
                    source="synthetic",
                    splits=[dict(effective_date=DAYS[3], new_shares=2, old_shares=1)],
                    dividends=[],
                ),
            ),
            market_hours=hours,
        )
    ).encode()
    metadata = dict(
        schema_version=2,
        symbol="TEST",
        format=fmt,
        kind="EQUITY",
        source="fixture",
        sha256="a" * 64,
        calendar_sha256=sha256(calendar).hexdigest(),
        adjustment="raw",
        availability="assumed_at_bar_close",
    )
    if fmt in ("pattern-spot-daily", "pattern-hourly"):
        metadata = {"symbol": "TEST", "format": fmt, "source": "fixture", "sha256": "a" * 64}
    output = BytesIO()
    with ZipFile(output, "w") as z:
        z.writestr("metadata.json", json.dumps(metadata | changes))
        z.writestr("bars.csv", "".join(rows))
        if "calendar_sha256" in metadata:
            z.writestr("calendar.json", calendar)
    return output.getvalue()


class PatternArchiveTests(TestCase):
    def test_calendar_keeps_holidays_and_resets_at_a_split(self):
        history = read_history(archive())
        self.assertIsNotNone(history.calendar_sha256)
        self.assertEqual([x.reset for x in history.samples], [False, False, False, True])
        self.assertEqual(history.samples[2].bar.closed_at.hour, 17)
        minute = read_history(archive("pattern-minute")).samples
        self.assertEqual(len(minute), 1380)
        self.assertTrue(minute[989].session_end)
        self.assertFalse(minute[988].session_end)
        self.assertEqual([i for i, x in enumerate(minute) if x.reset], [990])
        self.assertTrue(minute[990].session_open)

    def test_incomplete_sessions_are_not_imputed(self):
        for fmt, omit in (("pattern-daily", 1), ("pattern-minute", 989), ("pattern-daily", -1)):
            with self.subTest(fmt=fmt, omit=omit), self.assertRaisesRegex(ValueError, "calendar"):
                read_history(archive(fmt, omit))

    def test_calendar_digest_and_price_policy_are_required(self):
        for changes in (
            dict(availability="delayed"),
            dict(adjustment="adjusted"),
            dict(calendar_sha256="b" * 64),
            dict(schema_version=1),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                read_history(archive(**changes))

    def test_spot_clocks_require_two_distinct_currencies(self):
        for fmt in ("pattern-hourly", "pattern-spot-daily"):
            for symbol in ("BTC", "BTC/EUR/USD", "BTC/BTC"):
                with (
                    self.subTest(fmt=fmt, symbol=symbol),
                    self.assertRaisesRegex(ValueError, "spot pair"),
                ):
                    read_history(archive(fmt, symbol=symbol))
