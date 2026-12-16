"""Corporate reference events, not account cash flows or payment guarantees."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import IntEnum
from typing import Generic, TypeVar

from tinvest_devkit.catalog import require_uid
from tinvest_devkit.instrument_cards import ReferenceMoney
from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal

MAX_EVENT_WINDOW = timedelta(days=366)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
T = TypeVar("T")


class BondEventKind(IntEnum):
    COUPON = 1
    CALL = 2
    MATURITY = 3
    CONVERSION = 4


@dataclass(frozen=True)
class EventWindow:
    requested_instrument_uid: str
    from_: datetime
    to: datetime


@dataclass(frozen=True)
class CouponEvent:
    figi: str | None
    coupon_date: datetime | None
    coupon_number: int
    fix_date: datetime | None
    pay_one_bond: ReferenceMoney
    coupon_type: int
    coupon_start_date: datetime | None
    coupon_end_date: datetime | None
    coupon_period: int


@dataclass(frozen=True)
class DividendEvent:
    dividend_net: ReferenceMoney
    payment_date: datetime | None
    declared_date: datetime | None
    last_buy_date: datetime | None
    dividend_type: str
    record_date: datetime | None
    regularity: str
    close_price: ReferenceMoney
    yield_value: Decimal
    created_at: datetime | None


@dataclass(frozen=True)
class BondEvent:
    returned_instrument_id: str
    event_number: int
    event_date: datetime | None
    event_type: int
    event_total_vol: Decimal
    fix_date: datetime | None
    rate_date: datetime | None
    default_date: datetime | None
    real_pay_date: datetime | None
    pay_date: datetime | None
    pay_one_bond: ReferenceMoney
    money_flow_val: ReferenceMoney
    execution: str
    operation_type: str
    value: Decimal
    note: str
    convert_to_fin_tool_id: str | None
    coupon_start_date: datetime | None
    coupon_end_date: datetime | None
    coupon_period: int
    coupon_interest_rate: Decimal


@dataclass(frozen=True)
class EventCalendar(Generic[T]):
    window: EventWindow
    filter_basis: str
    events: tuple[T, ...]
    requested_kind: BondEventKind | None = None
    expected_response_id: str | None = None


def event_window(uid: str, from_: datetime, to: datetime) -> EventWindow:
    require_uid(uid, "instrument_uid")
    if any(not isinstance(value, datetime) or value.utcoffset() is None
           for value in (from_, to)):
        raise ValueError("corporate action window requires timezone-aware datetimes")
    start, end = from_.astimezone(timezone.utc), to.astimezone(timezone.utc)
    if start < _EPOCH or not timedelta(0) < end - start <= MAX_EVENT_WINDOW:
        raise ValueError("corporate action window must be positive, after epoch and at most 366 days")
    return EventWindow(uid, start, end)


def _date(value: datetime) -> datetime | None:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("invalid corporate action timestamp")
    return None if value == _EPOCH else value.astimezone(timezone.utc)


def _money(value) -> ReferenceMoney:
    # Empty currency or zero in decoded SDK messages does not prove presence.
    return ReferenceMoney(money_value_to_decimal(value), value.currency)


def map_coupons(response, window: EventWindow,
                expected_figi: str | None) -> EventCalendar[CouponEvent]:
    events = []
    for row in response.events:
        if expected_figi is not None and row.figi != expected_figi:
            raise ValueError("unexpected coupon FIGI")
        events.append(CouponEvent(
            row.figi or None, _date(row.coupon_date), row.coupon_number,
            _date(row.fix_date), _money(row.pay_one_bond), int(row.coupon_type),
            _date(row.coupon_start_date), _date(row.coupon_end_date), row.coupon_period,
        ))
    return EventCalendar(window, "coupon_date", tuple(events),
                         expected_response_id=expected_figi)


def map_dividends(response, window: EventWindow) -> EventCalendar[DividendEvent]:
    # The pinned Dividend does not echo any instrument identity.
    return EventCalendar(window, "record_date", tuple(
        DividendEvent(
            _money(row.dividend_net), _date(row.payment_date), _date(row.declared_date),
            _date(row.last_buy_date), row.dividend_type, _date(row.record_date),
            row.regularity, _money(row.close_price), quotation_to_decimal(row.yield_value),
            _date(row.created_at),
        )
        for row in response.dividends
    ))


def map_bond_events(response, window: EventWindow, kind: BondEventKind,
                    expected_response_id: str | None) -> EventCalendar[BondEvent]:
    expected = {window.requested_instrument_uid}
    if expected_response_id is not None:
        expected.add(expected_response_id)
    events = []
    for row in response.events:
        if row.instrument_id not in expected:
            raise ValueError("unexpected bond event instrument identity")
        if int(row.event_type) != int(kind):
            raise ValueError("unexpected bond event type")
        events.append(BondEvent(
            row.instrument_id, row.event_number, _date(row.event_date), int(row.event_type),
            quotation_to_decimal(row.event_total_vol), _date(row.fix_date), _date(row.rate_date),
            _date(row.default_date), _date(row.real_pay_date), _date(row.pay_date),
            _money(row.pay_one_bond), _money(row.money_flow_val), row.execution,
            row.operation_type, quotation_to_decimal(row.value), row.note,
            row.convert_to_fin_tool_id or None, _date(row.coupon_start_date),
            _date(row.coupon_end_date), row.coupon_period,
            quotation_to_decimal(row.coupon_interest_rate),
        ))
    # No assumption of completeness, stable unique IDs or cross-method deduplication.
    return EventCalendar(window, "broker_defined_period", tuple(events), kind, expected_response_id)
