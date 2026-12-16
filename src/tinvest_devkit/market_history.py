"""Read-only trade tape and session close snapshots for the pinned SDK."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import IntEnum

from tinvest_devkit.catalog import require_uid
from tinvest_devkit.mapper import quotation_to_decimal

MAX_CLOSE_PRICE_BATCH = 100
MAX_TRADE_WINDOW = timedelta(hours=1)


class TradeSource(IntEnum):
    EXCHANGE = 1
    DEALER = 2
    ALL = 3


@dataclass(frozen=True)
class MarketTrade:
    """Anonymous event: no unique trade ID or currency supplied by this SDK."""

    instrument_uid: str
    figi: str | None
    ticker: str
    class_code: str
    price: Decimal
    quantity_lots: int
    direction: int
    source: int
    timestamp: datetime


@dataclass(frozen=True)
class TradeTape:
    instrument_uid: str
    from_: datetime
    to: datetime
    source: TradeSource
    trades: tuple[MarketTrade, ...]


@dataclass(frozen=True)
class SessionClosePrice:
    instrument_uid: str
    figi: str | None
    ticker: str
    class_code: str
    price: Decimal
    evening_session_price: Decimal
    timestamp: datetime
    evening_session_timestamp: datetime


@dataclass(frozen=True)
class ClosePriceBatch:
    requested_uids: tuple[str, ...]
    prices: tuple[SessionClosePrice, ...]
    missing_uids: tuple[str, ...]


def trade_window(from_: datetime, to: datetime) -> tuple[datetime, datetime]:
    if any(not isinstance(value, datetime) or value.utcoffset() is None
           for value in (from_, to)):
        raise ValueError("trade window requires timezone-aware datetimes")
    start, end = from_.astimezone(timezone.utc), to.astimezone(timezone.utc)
    if not timedelta(0) < end - start <= MAX_TRADE_WINDOW:
        raise ValueError("trade window must be positive and at most one hour")
    return start, end


def close_price_uids(values: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        raise ValueError("instrument_uids must be a list or tuple")
    if len(values) > MAX_CLOSE_PRICE_BATCH:
        raise ValueError("close price batch exceeds local limit of 100")
    result = tuple(require_uid(value, "instrument_uid") for value in values)
    if len(set(result)) != len(result):
        raise ValueError("duplicate requested instrument_uid")
    return result


def map_trade_tape(response, uid: str, start: datetime, end: datetime,
                   source: TradeSource) -> TradeTape:
    trades = []
    for value in response.trades:
        if value.instrument_uid != uid:
            raise ValueError("GetLastTrades returned a different instrument UID")
        if value.quantity <= 0:
            raise ValueError("invalid market trade lot count")
        if value.time.utcoffset() is None or not start <= value.time <= end:
            raise ValueError("market trade timestamp outside requested window")
        trades.append(MarketTrade(
            uid, value.figi or None, value.ticker, value.class_code,
            quotation_to_decimal(value.price), value.quantity,
            int(value.direction), int(value.trade_source), value.time,
        ))
    # Equal anonymous events may be separate trades; keep multiplicity and order.
    return TradeTape(uid, start, end, source, tuple(trades))


def map_close_prices(response, requested: tuple[str, ...]) -> ClosePriceBatch:
    expected = set(requested)
    seen = set()
    rows = []
    for value in response.close_prices:
        uid = value.instrument_uid
        if uid not in expected or uid in seen:
            raise ValueError("unexpected or duplicate close price instrument UID")
        seen.add(uid)
        rows.append(SessionClosePrice(
            uid, value.figi or None, value.ticker, value.class_code,
            quotation_to_decimal(value.price), quotation_to_decimal(value.evening_session_price),
            value.time, value.evening_session_price_time,
        ))
    return ClosePriceBatch(requested, tuple(rows), tuple(uid for uid in requested if uid not in seen))
