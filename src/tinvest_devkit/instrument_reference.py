"""Read-only trading calendar and futures reference parameters."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal

MAX_SCHEDULE_WINDOW = timedelta(days=7)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True)
class TradingInterval:
    interval_type: str
    start: datetime
    end: datetime


@dataclass(frozen=True)
class TradingDay:
    date: datetime
    is_trading_day: bool
    start_time: datetime | None
    end_time: datetime | None
    opening_auction_start_time: datetime | None
    opening_auction_end_time: datetime | None
    closing_auction_start_time: datetime | None
    closing_auction_end_time: datetime | None
    evening_opening_auction_start_time: datetime | None
    evening_start_time: datetime | None
    evening_end_time: datetime | None
    clearing_start_time: datetime | None
    clearing_end_time: datetime | None
    premarket_start_time: datetime | None
    premarket_end_time: datetime | None
    intervals: tuple[TradingInterval, ...]


@dataclass(frozen=True)
class TradingSchedule:
    requested_exchange: str
    from_: datetime
    to: datetime
    exchange_returned: bool
    days: tuple[TradingDay, ...]


@dataclass(frozen=True)
class FuturesMargin:
    """Reference parameters, not account-specific collateral or authorization."""

    requested_instrument_uid: str
    initial_margin_on_buy: Decimal
    buy_currency: str
    initial_margin_on_sell: Decimal
    sell_currency: str
    min_price_increment: Decimal
    min_price_increment_amount: Decimal


def schedule_window(from_: datetime, to: datetime) -> tuple[datetime, datetime]:
    if any(not isinstance(value, datetime) or value.utcoffset() is None
           for value in (from_, to)):
        raise ValueError("schedule requires timezone-aware datetimes")
    start, end = from_.astimezone(timezone.utc), to.astimezone(timezone.utc)
    if not timedelta(0) < end - start <= MAX_SCHEDULE_WINDOW:
        raise ValueError("schedule window must be positive and at most seven days")
    return start, end


def _schedule_time(value: datetime) -> datetime | None:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("invalid schedule timestamp")
    # SDK converts an absent Timestamp to epoch. For a contemporary trading
    # calendar epoch is not a usable session time; presence is not proven.
    return None if value == _EPOCH else value.astimezone(timezone.utc)


def _day(value) -> TradingDay:
    date = _schedule_time(value.date)
    if date is None:
        raise ValueError("missing trading day date")
    intervals = []
    for row in value.intervals:
        start, end = _schedule_time(row.interval.start_ts), _schedule_time(row.interval.end_ts)
        if not row.type.strip() or start is None or end is None or start >= end:
            raise ValueError("invalid trading interval")
        intervals.append(TradingInterval(row.type, start, end))
    names = (
        "start_time", "end_time", "opening_auction_start_time",
        "opening_auction_end_time", "closing_auction_start_time",
        "closing_auction_end_time", "evening_opening_auction_start_time",
        "evening_start_time", "evening_end_time", "clearing_start_time",
        "clearing_end_time", "premarket_start_time", "premarket_end_time",
    )
    return TradingDay(date=date, is_trading_day=value.is_trading_day,
                      intervals=tuple(intervals),
                      **{name: _schedule_time(getattr(value, name)) for name in names})


def map_trading_schedule(response, exchange: str, start: datetime,
                         end: datetime) -> TradingSchedule:
    if not response.exchanges:
        return TradingSchedule(exchange, start, end, False, ())
    if len(response.exchanges) != 1 or response.exchanges[0].exchange != exchange:
        raise ValueError("unexpected or duplicate schedule exchange")
    days = tuple(_day(value) for value in response.exchanges[0].days)
    if len({day.date for day in days}) != len(days):
        raise ValueError("duplicate trading day date")
    return TradingSchedule(exchange, start, end, True, days)


def map_futures_margin(response, uid: str) -> FuturesMargin:
    return FuturesMargin(
        uid,
        money_value_to_decimal(response.initial_margin_on_buy),
        response.initial_margin_on_buy.currency,
        money_value_to_decimal(response.initial_margin_on_sell),
        response.initial_margin_on_sell.currency,
        quotation_to_decimal(response.min_price_increment),
        quotation_to_decimal(response.min_price_increment_amount),
    )
