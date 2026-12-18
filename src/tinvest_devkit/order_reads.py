"""Immutable read-only order snapshots for the pinned SDK.

Account ID is request context, not a server-echoed field. SDK-default
timestamps, prices and trailing data do not establish field presence.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import IntEnum

from t_tech.invest.grpc import orders_pb2

from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal


class OrderIdKind(IntEnum):
    EXCHANGE = 1
    REQUEST = 2


class OrderStatus(IntEnum):
    FILL = 1
    REJECTED = 2
    CANCELLED = 3
    NEW = 4
    PARTIALLY_FILLED = 5


class OrderWindowLimitError(ValueError):
    """Provider response reaches the documented cap; narrow the window."""


class OrderPriceKind(IntEnum):
    POINT = 1
    CURRENCY = 2


@dataclass(frozen=True)
class OrderMoney:
    value: Decimal
    currency: str


@dataclass(frozen=True)
class OrderFill:
    trade_id: str | None
    price: OrderMoney
    quantity_lots: int
    execution_time: datetime | None
    execution_time_nanos: int | None = None
    missing_message_fields: tuple[str, ...] | None = None


@dataclass(frozen=True)
class OrderSnapshot:
    requested_account_id: str
    exchange_order_id: str | None
    request_id: str | None
    instrument_uid: str | None
    figi: str | None
    ticker: str
    class_code: str
    status: int
    direction: int
    order_type: int
    order_date: datetime | None
    lots_requested: int
    lots_executed: int
    currency: str
    initial_order_price: OrderMoney
    executed_order_price: OrderMoney
    total_order_amount: OrderMoney
    average_position_price: OrderMoney
    initial_security_price: OrderMoney
    initial_commission: OrderMoney
    executed_commission: OrderMoney
    service_commission: OrderMoney
    fills: tuple[OrderFill, ...]
    requested_price_kind: OrderPriceKind | None = None
    order_date_nanos: int | None = None
    missing_message_fields: tuple[str, ...] | None = None


@dataclass(frozen=True)
class OrderWindow:
    requested_account_id: str
    from_: datetime
    to: datetime
    statuses: tuple[OrderStatus, ...]
    orders: tuple[OrderSnapshot, ...]


@dataclass(frozen=True)
class TrailingSnapshot:
    indent: Decimal
    indent_type: int
    spread: Decimal
    spread_type: int
    status: int
    price: Decimal
    extremum: Decimal


@dataclass(frozen=True)
class StopOrderSnapshot:
    requested_account_id: str
    stop_order_id: str
    exchange_order_id: str | None
    instrument_uid: str | None
    figi: str | None
    ticker: str
    class_code: str
    status: int
    direction: int
    order_type: int
    take_profit_type: int
    exchange_order_type: int
    instant_execution: bool
    lots_requested: int
    currency: str
    create_date: datetime | None
    activation_date_time: datetime | None
    expiration_time: datetime | None
    price: OrderMoney
    stop_price: OrderMoney
    trailing_data: TrailingSnapshot
    create_date_nanos: int | None = None
    activation_date_time_nanos: int | None = None
    expiration_time_nanos: int | None = None
    missing_message_fields: tuple[str, ...] | None = None


def _money(value) -> OrderMoney:
    return OrderMoney(money_value_to_decimal(value), value.currency)


def _identity(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or any(c.isspace() for c in value):
        raise ValueError("Invalid broker order identity")
    return value


def _missing(value):
    return tuple(field.name for field in value.DESCRIPTOR.fields
                 if field.message_type is not None and not field.is_repeated
                 and not value.HasField(field.name))


def _wire_time(value, name):
    if not value.HasField(name):
        return None, None
    raw = getattr(value, name)
    if not -62135596800 <= raw.seconds <= 253402300799 or not 0 <= raw.nanos < 1_000_000_000:
        raise ValueError("invalid wire order timestamp")
    return raw.ToDatetime(tzinfo=timezone.utc), raw.nanos


def _fill(stage):
    wire = isinstance(stage, orders_pb2.OrderStage)
    stamp, nanos = _wire_time(stage, "execution_time") if wire else (stage.execution_time, None)
    return OrderFill(_identity(stage.trade_id), _money(stage.price), stage.quantity,
                     stamp, nanos, _missing(stage) if wire else None)


def map_order(value, account_id: str, *,
              requested_price_kind: OrderPriceKind | None = None) -> OrderSnapshot:
    exchange_id = _identity(value.order_id)
    request_id = _identity(value.order_request_id)
    if exchange_id is None and request_id is None:
        raise ValueError("Order response has no identity")
    if not 0 <= value.lots_executed <= value.lots_requested:
        raise ValueError("Invalid order lot counts")
    fills = tuple(_fill(stage) for stage in value.stages)
    wire = isinstance(value, orders_pb2.OrderState)
    stamp, nanos = _wire_time(value, "order_date") if wire else (value.order_date, None)
    if any(fill.quantity_lots < 0 for fill in fills):
        raise ValueError("Invalid fill lot count")
    return OrderSnapshot(
        account_id, exchange_id, request_id, value.instrument_uid or None,
        value.figi or None, value.ticker, value.class_code,
        int(value.execution_report_status), int(value.direction), int(value.order_type),
        stamp, value.lots_requested, value.lots_executed, value.currency,
        _money(value.initial_order_price), _money(value.executed_order_price),
        _money(value.total_order_amount), _money(value.average_position_price),
        _money(value.initial_security_price), _money(value.initial_commission),
        _money(value.executed_commission), _money(value.service_commission), fills,
        requested_price_kind, nanos, _missing(value) if wire else None,
    )


def map_orders(values, account_id: str) -> tuple[OrderSnapshot, ...]:
    result = tuple(map_order(value, account_id) for value in values)
    for field in ("exchange_order_id", "request_id"):
        identities = [getattr(row, field) for row in result if getattr(row, field) is not None]
        if len(identities) != len(set(identities)):
            raise ValueError("Duplicate broker order identity")
    return result


def map_stop_orders(values, account_id: str) -> tuple[StopOrderSnapshot, ...]:
    result = []
    seen = set()
    for value in values:
        identity = _identity(value.stop_order_id)
        if identity is None or identity in seen:
            raise ValueError("Missing or duplicate stop order identity")
        seen.add(identity)
        if value.lots_requested < 0:
            raise ValueError("Invalid stop order lot count")
        trailing = value.trailing_data
        wire = hasattr(value, "HasField")
        times = tuple(_wire_time(value, name) if wire else (getattr(value, name), None)
                      for name in ("create_date", "activation_date_time", "expiration_time"))
        stamps = tuple(item[0] for item in times)
        result.append(StopOrderSnapshot(
            account_id, identity, _identity(value.exchange_order_id),
            value.instrument_uid or None, value.figi or None,
            value.ticker, value.class_code, int(value.status), int(value.direction),
            int(value.order_type), int(value.take_profit_type), int(value.exchange_order_type),
            bool(value.instant_execution), value.lots_requested, value.currency,
            *stamps,
            _money(value.price), _money(value.stop_price),
            TrailingSnapshot(
                quotation_to_decimal(trailing.indent), int(trailing.indent_type),
                quotation_to_decimal(trailing.spread), int(trailing.spread_type),
                int(trailing.status), quotation_to_decimal(trailing.price),
                quotation_to_decimal(trailing.extr),
            ),
            *(item[1] for item in times),
            _missing(value) if wire else None,
        ))
    return tuple(result)


def order_window(from_: datetime, to: datetime, statuses: tuple[OrderStatus, ...]):
    if (not isinstance(from_, datetime) or not isinstance(to, datetime)
            or from_.tzinfo is None or to.tzinfo is None
            or from_.utcoffset() is None or to.utcoffset() is None):
        raise ValueError("order window requires timezone-aware timestamps")
    start, end = from_.astimezone(timezone.utc), to.astimezone(timezone.utc)
    if not timedelta(0) < end - start <= timedelta(hours=1):
        raise ValueError("order window must be positive and no longer than one hour")
    if (not isinstance(statuses, tuple) or not statuses
            or any(not isinstance(status, OrderStatus) for status in statuses)
            or len(set(statuses)) != len(statuses)):
        raise ValueError("explicit unique OrderStatus tuple required")
    return start, end


def _epoch_nanos(value):
    delta = value - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000


def map_order_window(response, account_id, start, end, statuses):
    if not isinstance(response, orders_pb2.GetOrdersResponse):
        raise ValueError("wire GetOrders response required")
    if len(response.orders) >= 100:
        raise OrderWindowLimitError("GetOrders reached the documented 100-row cap; narrow the window")
    lower, upper = _epoch_nanos(start), _epoch_nanos(end)
    for row in response.orders:
        if row.execution_report_status not in statuses:
            raise ValueError("GetOrders response status outside requested filter")
        if not row.HasField("order_date"):
            raise ValueError("GetOrders response has no order_date")
        timestamp = row.order_date
        if not 0 <= timestamp.nanos < 1_000_000_000:
            raise ValueError("invalid wire order timestamp")
        exact = timestamp.seconds * 1_000_000_000 + timestamp.nanos
        if not lower <= exact <= upper:
            raise ValueError("GetOrders response date outside requested window")
    return OrderWindow(account_id, start, end, statuses, map_orders(response.orders, account_id))
