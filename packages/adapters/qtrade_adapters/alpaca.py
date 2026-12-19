import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from fractions import Fraction
from time import sleep

import httpx
from qtrade_engine.backtest import Candle
from websockets.exceptions import ConnectionClosed, InvalidHandshake
from websockets.sync.client import connect
from websockets.sync.connection import Connection

from qtrade_adapters.equities import (
    MARKET_ZONE,
    MINUTE,
    Feed,
    Observation,
    Session,
    parse_minute_bar,
)

DATA_URL = "https://data.alpaca.markets/v2/stocks/bars"
CALENDAR_URL = "https://paper-api.alpaca.markets/v2/calendar"
IEX_URL = "wss://stream.data.alpaca.markets/v2/iex"


@dataclass(frozen=True)
class Capture:
    started_at: datetime
    ended_at: datetime
    reconnects: int
    interrupted: bool
    observations: tuple[Observation, ...]


class AlpacaError(ValueError):
    pass


def _get(client: httpx.Client, url: str, params: dict[str, str]) -> object:
    for retry in (0, 1, 2):
        response = client.get(url, params=params)
        if retry < 2 and response.status_code in (429, 502, 503, 504):
            delay = response.headers.get("Retry-After", "")
            sleep(min(int(delay), 10) if delay.isascii() and delay.isdigit() else 2**retry)
            continue
        if not response.is_success:
            raise AlpacaError(f"Alpaca returned HTTP {response.status_code}")
        return response.json(parse_float=Decimal)
    raise AssertionError("Unreachable retry state")


def get_session(client: httpx.Client, day: date) -> Session:
    sessions = get_sessions(client, day, day)
    if not sessions:
        raise AlpacaError(f"No regular US equity session on {day.isoformat()}")
    return sessions[0]


def get_sessions(client: httpx.Client, start: date, end: date) -> tuple[Session, ...]:
    if start > end:
        raise ValueError("Market calendar start must not follow its end")
    rows = _get(client, CALENDAR_URL, {"start": start.isoformat(), "end": end.isoformat()})
    if not isinstance(rows, list) or len(rows) > (end - start).days + 1:
        raise AlpacaError("Invalid Alpaca regular-session calendar")
    sessions: list[Session] = []
    for item in rows:
        if not isinstance(item, dict):
            raise AlpacaError("Invalid Alpaca regular-session calendar")
        day_text, opens, closes = item.get("date"), item.get("open"), item.get("close")
        if (
            not isinstance(day_text, str)
            or not isinstance(opens, str)
            or not isinstance(closes, str)
        ):
            raise AlpacaError("Invalid Alpaca regular-session boundaries")
        day = date.fromisoformat(day_text)
        if (
            day.isoformat() != day_text
            or not start <= day <= end
            or (sessions and day <= sessions[-1].day)
        ):
            raise AlpacaError("Alpaca calendar dates are unordered or outside the range")
        sessions.append(
            Session(
                day,
                datetime.combine(day, time.fromisoformat(opens), MARKET_ZONE).astimezone(UTC),
                datetime.combine(day, time.fromisoformat(closes), MARKET_ZONE).astimezone(UTC),
            )
        )
    return tuple(sessions)


def history(
    client: httpx.Client, session: Session, symbols: tuple[str, ...], feed: Feed
) -> tuple[Observation, ...]:
    params = {
        "symbols": ",".join(symbols),
        "start": session.opens_at.isoformat(),
        "end": (session.closes_at - MINUTE).isoformat(),
        "timeframe": "1Min",
        "feed": feed,
        "adjustment": "raw",
        "currency": "USD",
        "limit": "10000",
        "sort": "asc",
        "asof": session.day.isoformat(),
    }
    seen_tokens: set[str] = set()
    bars: dict[tuple[str, datetime], Observation] = {}
    while True:
        response = _get(client, DATA_URL, params)
        if not isinstance(response, dict) or not isinstance(response.get("bars"), dict):
            raise AlpacaError("Invalid Alpaca historical bars response")
        for symbol, rows in response["bars"].items():
            if symbol not in symbols or not isinstance(rows, list):
                raise AlpacaError("Historical response contains unexpected symbols or bars")
            for row in rows:
                candle = parse_minute_bar(row)
                if not session.contains(candle):
                    raise AlpacaError("Historical response contains a bar outside the session")
                key = symbol, candle.opened_at
                previous = bars.get(key)
                if previous is not None and previous.candle != candle:
                    raise AlpacaError("Conflicting historical bars across response pages")
                bars[key] = Observation(symbol, candle, None)
        token = response.get("next_page_token")
        if token is None:
            return tuple(bars[key] for key in sorted(bars))
        if not isinstance(token, str) or not token or token in seen_tokens:
            raise AlpacaError("Invalid historical pagination token")
        seen_tokens.add(token)
        params["page_token"] = token


def _messages(frame: str | bytes) -> list[dict[str, object]]:
    data: object = json.loads(frame, parse_float=Decimal)
    if not isinstance(data, list) or not data or any(not isinstance(item, dict) for item in data):
        raise AlpacaError("Invalid Alpaca stream frame")
    for item in data:
        if item.get("T") == "error":
            code = item.get("code")
            if code in (407, 500):
                raise ConnectionError("Alpaca stream was interrupted")
            raise AlpacaError(
                f"Alpaca rejected streaming (code {code if type(code) is int else 'unknown'})"
            )
    return data


def _subscribe(socket: Connection, symbols: tuple[str, ...]) -> None:
    channels = ("bars", "updatedBars")
    for _ in range(2):
        reply = _messages(socket.recv(timeout=10))
        if reply == [{"T": "success", "msg": "authenticated"}]:
            break
        if reply != [{"T": "success", "msg": "connected"}]:
            raise AlpacaError("Alpaca did not authenticate the stream")
    else:
        raise AlpacaError("Alpaca did not authenticate the stream")
    socket.send(json.dumps({"action": "subscribe", **dict.fromkeys(channels, symbols)}))
    ack, *extra = _messages(socket.recv(timeout=10))
    if (
        extra
        or ack.get("T") != "subscription"
        or any(
            not isinstance(values := ack.get(channel), list)
            or sorted(value for value in values if isinstance(value, str)) != list(symbols)
            or len(values) != len(symbols)
            for channel in channels
        )
    ):
        raise AlpacaError("Alpaca did not confirm the full bar subscription")


def capture_iex(
    session: Session,
    symbols: tuple[str, ...],
    headers: dict[str, str],
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Capture:
    started = clock()
    deadline = session.closes_at + MINUTE
    if started >= session.closes_at:
        raise ValueError("Start IEX capture before the regular session closes")
    observations: list[Observation] = []
    latest: dict[tuple[str, datetime], Candle] = {}
    reconnects = 0
    interrupted = False
    try:
        while clock() < deadline:
            try:
                with connect(
                    IEX_URL,
                    additional_headers=headers,
                    proxy=None,
                    open_timeout=10,
                    close_timeout=2,
                ) as ws:
                    _subscribe(ws, symbols)
                    while (remaining := (deadline - clock()).total_seconds()) > 0:
                        try:
                            frame = ws.recv(timeout=remaining)
                        except TimeoutError:
                            break
                        received = clock()
                        for row in _messages(frame):
                            if row.get("T") not in ("b", "u"):
                                continue
                            symbol = row.get("S")
                            if not isinstance(symbol, str) or symbol not in symbols:
                                raise AlpacaError("Unexpected symbol in the IEX stream")
                            candle = parse_minute_bar(row)
                            key = symbol, candle.opened_at
                            if session.contains(candle) and latest.get(key) != candle:
                                observations.append(Observation(symbol, candle, received))
                                latest[key] = candle
            except InvalidHandshake as error:
                raise AlpacaError("Alpaca refused the IEX WebSocket handshake") from error
            except (OSError, ConnectionClosed):
                reconnects += 1
                if (remaining := (deadline - clock()).total_seconds()) > 0:
                    sleep(min(2, remaining))
    except KeyboardInterrupt:
        interrupted = True
    return Capture(started, clock(), reconnects, interrupted, tuple(observations))


def corporate_actions(
    client: httpx.Client, start: date, end: date, symbol: str
) -> dict[str, object]:
    today = datetime.now(MARKET_ZONE).date()
    # The API filters by processing date; the replay uses the event's effective date.
    margin = timedelta(days=90)
    params = {
        "symbols": symbol,
        "start": (start - margin).isoformat(),
        "end": min(end + margin, today).isoformat(),
        "limit": "1000",
    }
    splits: list[dict[str, object]] = []
    dividends: list[dict[str, object]] = []
    seen: set[str] = set()
    for _ in range(5):
        page = _get(client, "https://data.alpaca.markets/v1/corporate-actions", params)
        if not isinstance(page, dict) or "corporate_actions" not in page:
            raise AlpacaError("Invalid Alpaca corporate actions response")
        groups = page["corporate_actions"]
        if groups is not None and not isinstance(groups, dict):
            raise AlpacaError("Invalid Alpaca corporate action groups")
        for group, items in (groups or {}).items():
            if not isinstance(items, list):
                raise AlpacaError("Invalid Alpaca corporate action list")
            for item in items:
                if not isinstance(item, dict):
                    raise AlpacaError("Invalid Alpaca corporate action")
                effective = (
                    item.get("ex_date") or item.get("effective_date") or item.get("process_date")
                )
                if not isinstance(effective, str):
                    raise AlpacaError("A corporate action has no usable date")
                if not start <= date.fromisoformat(effective) <= end:
                    continue
                if group in ("forward_splits", "reverse_splits"):
                    try:
                        ratio = Fraction(Decimal(str(item.get("new_rate")))) / Fraction(
                            Decimal(str(item.get("old_rate")))
                        )
                    except (ArithmeticError, ValueError):
                        raise AlpacaError("Alpaca returned an invalid split ratio") from None
                    if (
                        ratio <= 0
                        or item.get("symbol") != symbol
                        or item.get("due_bill_redemption_date")
                    ):
                        raise AlpacaError("This split requires manually reviewed corporate actions")
                    splits.append(
                        {
                            "effective_date": effective,
                            "new_shares": ratio.numerator,
                            "old_shares": ratio.denominator,
                        }
                    )
                elif group == "cash_dividends":
                    if (
                        item.get("symbol") != symbol
                        or item.get("currency") not in (None, "", "USD")
                        or item.get("foreign") is True
                        or item.get("due_bill_on_date")
                        or not isinstance(item.get("id"), str)
                        or not isinstance(item.get("payable_date"), str)
                        or item.get("rate") is None
                    ):
                        raise AlpacaError(
                            "This dividend requires manually reviewed corporate actions"
                        )
                    dividends.append(
                        {
                            "event_id": item["id"],
                            "ex_date": effective,
                            "pay_date": item["payable_date"],
                            "amount_per_share": str(item["rate"]),
                        }
                    )
                else:
                    raise AlpacaError("This period contains an unsupported corporate action")
        token = page.get("next_page_token")
        if token is None:
            return {
                "source": "Alpaca Market Data corporate actions (90-day processing margin)",
                "splits": splits,
                "dividends": dividends,
            }
        if not isinstance(token, str) or not token or token in seen:
            break
        seen.add(token)
        params["page_token"] = token
    raise AlpacaError("Invalid or excessive corporate action pagination")
