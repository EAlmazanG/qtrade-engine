from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx

from qtrade_adapters.equities import MINUTE, Observation, Session, parse_minute_bar

API = "https://api.massive.com/v2/aggs/ticker"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MILLISECOND = timedelta(milliseconds=1)


def historical_sip(
    client: httpx.Client, session: Session, symbols: tuple[str, ...]
) -> tuple[Observation, ...]:
    start = (session.opens_at - EPOCH) // MILLISECOND
    end = (session.closes_at - EPOCH) // MILLISECOND - 1
    observations = []
    for symbol in symbols:
        response = client.get(
            f"{API}/{symbol}/range/1/minute/{start}/{end}",
            params={"adjusted": "false", "sort": "asc", "limit": "50000"},
        )
        if not response.is_success:
            raise ValueError(f"Massive returned HTTP {response.status_code}")
        payload: object = response.json(parse_float=Decimal)
        if (
            not isinstance(payload, dict)
            or payload.get("ticker") != symbol
            or payload.get("adjusted") is not False
            or payload.get("status") not in ("OK", "DELAYED")
            or payload.get("next_url")
        ):
            raise ValueError("Expected a complete unadjusted Massive minute-bar response")
        rows = payload.get("results", [])
        if not isinstance(rows, list):
            raise ValueError("Invalid Massive minute bars")
        previous = None
        for row in rows:
            if not isinstance(row, dict) or type(row.get("t")) is not int:
                raise ValueError("Invalid Massive bar timestamp")
            opened = EPOCH + row["t"] * MILLISECOND
            candle = parse_minute_bar({**row, "t": opened.isoformat()})
            if not session.contains(candle) or (previous is not None and opened < previous):
                raise ValueError("Unexpected or out-of-order Massive minute bar")
            previous = opened + MINUTE
            observations.append(Observation(symbol, candle, None))
    return tuple(observations)
