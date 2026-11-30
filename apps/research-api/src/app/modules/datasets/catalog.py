from argparse import ArgumentParser
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from qtrade_adapters.kraken import INSTRUMENTS, read_trading_rules
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.modules.datasets.model import TradingRulesRecord
from app.modules.datasets.storage import register_instrument, venue_instrument_id


def record_trading_rules(
    database: Session, instrument: str, observed_at: datetime, raw: bytes
) -> None:
    if observed_at.utcoffset() is None:
        raise ValueError("The observation time must include an offset")
    rules = read_trading_rules(raw, instrument)
    identifier = venue_instrument_id(instrument)
    timestamp = observed_at.astimezone(UTC).isoformat(timespec="microseconds")
    digest = sha256(raw).hexdigest()
    register_instrument(database, instrument)
    database.execute(
        insert(TradingRulesRecord)
        .values(
            venue_instrument_id=identifier,
            observed_at=timestamp,
            symbol=rules.symbol,
            tick_size=str(rules.tick_size),
            lot_decimals=rules.lot_decimals,
            min_quantity=str(rules.min_quantity),
            min_notional=str(rules.min_notional),
            source_sha256=digest,
        )
        .on_conflict_do_nothing()
    )
    if database.get_one(TradingRulesRecord, (identifier, timestamp)).source_sha256 != digest:
        raise ValueError("A different AssetPairs response already exists for this observation")


def main() -> None:
    parser = ArgumentParser(description="Record a Kraken AssetPairs observation")
    parser.add_argument("instrument", choices=INSTRUMENTS)
    parser.add_argument("observed_at", type=datetime.fromisoformat)
    parser.add_argument("source", type=Path, help="Saved Kraken AssetPairs JSON response")
    args = parser.parse_args()
    try:
        with SessionLocal.begin() as database:
            record_trading_rules(
                database, args.instrument, args.observed_at, args.source.read_bytes()
            )
    except (OSError, ArithmeticError, ValueError) as error:
        parser.error(str(error))
    print("Trading rules recorded")


if __name__ == "__main__":
    main()
