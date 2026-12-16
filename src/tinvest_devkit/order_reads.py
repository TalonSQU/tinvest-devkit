"""Immutable read-only order snapshots for the pinned SDK.

Account ID is request context, not a server-echoed field. SDK-default
timestamps, prices and trailing data do not establish field presence.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import IntEnum

from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal


class OrderIdKind(IntEnum):
    EXCHANGE = 1
    REQUEST = 2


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
    execution_time: datetime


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
    order_date: datetime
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
    create_date: datetime
    activation_date_time: datetime
    expiration_time: datetime
    price: OrderMoney
    stop_price: OrderMoney
    trailing_data: TrailingSnapshot


def _money(value) -> OrderMoney:
    return OrderMoney(money_value_to_decimal(value), value.currency)


def _identity(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or any(c.isspace() for c in value):
        raise ValueError("Invalid broker order identity")
    return value


def map_order(value, account_id: str, *,
              requested_price_kind: OrderPriceKind | None = None) -> OrderSnapshot:
    exchange_id = _identity(value.order_id)
    request_id = _identity(value.order_request_id)
    if exchange_id is None and request_id is None:
        raise ValueError("Order response has no identity")
    if not 0 <= value.lots_executed <= value.lots_requested:
        raise ValueError("Invalid order lot counts")
    fills = tuple(OrderFill(
        _identity(stage.trade_id), _money(stage.price),
        stage.quantity, stage.execution_time,
    ) for stage in value.stages)
    if any(fill.quantity_lots < 0 for fill in fills):
        raise ValueError("Invalid fill lot count")
    return OrderSnapshot(
        account_id, exchange_id, request_id, value.instrument_uid or None,
        value.figi or None, value.ticker, value.class_code,
        int(value.execution_report_status), int(value.direction), int(value.order_type),
        value.order_date, value.lots_requested, value.lots_executed, value.currency,
        _money(value.initial_order_price), _money(value.executed_order_price),
        _money(value.total_order_amount), _money(value.average_position_price),
        _money(value.initial_security_price), _money(value.initial_commission),
        _money(value.executed_commission), _money(value.service_commission), fills,
        requested_price_kind,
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
        result.append(StopOrderSnapshot(
            account_id, identity, _identity(value.exchange_order_id),
            value.instrument_uid or None, value.figi or None,
            value.ticker, value.class_code, int(value.status), int(value.direction),
            int(value.order_type), int(value.take_profit_type), int(value.exchange_order_type),
            bool(value.instant_execution), value.lots_requested, value.currency,
            value.create_date, value.activation_date_time, value.expiration_time,
            _money(value.price), _money(value.stop_price),
            TrailingSnapshot(
                quotation_to_decimal(trailing.indent), int(trailing.indent_type),
                quotation_to_decimal(trailing.spread), int(trailing.spread_type),
                int(trailing.status), quotation_to_decimal(trailing.price),
                quotation_to_decimal(trailing.extr),
            ),
        ))
    return tuple(result)
