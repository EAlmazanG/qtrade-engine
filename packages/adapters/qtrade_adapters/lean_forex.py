import csv
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO, TextIOWrapper
from zipfile import BadZipFile, ZipFile

HOUR = timedelta(hours=1)
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class QuoteSide:
    opening: Decimal
    high: Decimal
    low: Decimal
    closing: Decimal
    last_size: Decimal

    def __post_init__(self) -> None:
        prices = (self.opening, self.high, self.low, self.closing)
        if any(not price.is_finite() or price <= 0 for price in prices) or not (
            self.low
            <= min(self.opening, self.closing)
            <= max(self.opening, self.closing)
            <= self.high
        ):
            raise ValueError("Invalid bid or ask OHLC")
        if not self.last_size.is_finite() or self.last_size < 0:
            raise ValueError("Invalid last quote size")


@dataclass(frozen=True)
class HourlyQuote:
    opened_at: datetime
    bid: QuoteSide
    ask: QuoteSide

    @property
    def closed_at(self) -> datetime:
        return self.opened_at + HOUR


def parse_hourly_forex_quotes(raw: bytes, pair: str) -> tuple[HourlyQuote, ...]:
    if (
        len(pair) != 7
        or pair[3] != "/"
        or not (pair.isascii() and pair[:3].isalpha() and pair[4:].isalpha() and pair.isupper())
    ):
        raise ValueError("Use an uppercase currency pair such as EUR/USD")
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise ValueError("The quote archive exceeds 16 MiB")
    member = pair.replace("/", "").lower() + ".csv"
    quotes: list[HourlyQuote] = []
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if archive.namelist() != [member]:
                raise ValueError("Expected one LEAN hourly quote CSV for the selected pair")
            entry = archive.getinfo(member)
            if entry.file_size > MAX_ARCHIVE_BYTES or entry.flag_bits & 1:
                raise ValueError("The quote member exceeds 16 MiB or is encrypted")
            with archive.open(entry) as csv_member, TextIOWrapper(csv_member, newline="") as source:
                for index, row in enumerate(csv.reader(source, strict=True), start=1):
                    try:
                        if len(row) != 11:
                            raise ValueError("Expected a time, bid and ask OHLC, and two sizes")
                        opened = datetime.strptime(row[0], "%Y%m%d %H:%M").replace(tzinfo=UTC)
                        if opened.minute or (quotes and opened <= quotes[-1].opened_at):
                            raise ValueError("Expected strictly ordered UTC hour boundaries")
                        bid = QuoteSide(*map(Decimal, row[1:6]))
                        ask = QuoteSide(*map(Decimal, row[6:11]))
                        if bid.opening > ask.opening or bid.closing > ask.closing:
                            raise ValueError("Bid exceeds ask at the opening or close")
                    except (ValueError, InvalidOperation) as error:
                        raise ValueError(f"Invalid LEAN quote at row {index}: {error}") from error
                    quotes.append(HourlyQuote(opened, bid, ask))
    except (BadZipFile, OSError, UnicodeError, csv.Error, NotImplementedError) as error:
        raise ValueError("Invalid LEAN hourly quote archive") from error
    if not quotes:
        raise ValueError("The quote archive contains no observations")
    return tuple(quotes)
