"""Read-only, explicitly single-account streams on the pinned SDK.

No order mutation, implicit all-account subscription, replay, deduplication
or automatic reconnect. Private event representations omit account contents.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal

from t_tech.invest.grpc import orders_pb2, orders_pb2_grpc

from tinvest_devkit import _transport
from tinvest_devkit.broker_reports import ReportTime
from tinvest_devkit.config import Settings
from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal
from tinvest_devkit.market_stream import (
    MAX_STREAM_MESSAGES, MarketStreamError, _PullStream, _time, _validate_stream,
)
from tinvest_devkit.order_reads import OrderMoney


@dataclass(frozen=True, repr=False)
class AccountStreamReady:
    account_id: str
    stream_id: str
    tracking_id: str


@dataclass(frozen=True, repr=False)
class AccountStreamPing:
    stream_id: str
    time: ReportTime
    ping_request_time: ReportTime | None


@dataclass(frozen=True, repr=False)
class AccountTrade:
    trade_id: str
    time: ReportTime | None
    price: Decimal | None
    quantity_pieces: int


@dataclass(frozen=True, repr=False)
class AccountTrades:
    account_id: str
    reported_order_id: str
    created_at: ReportTime | None
    direction: int
    figi: str
    instrument_uid: str
    trades: tuple[AccountTrade, ...]


@dataclass(frozen=True, repr=False)
class AccountOrderUpdate:
    account_id: str
    reported_order_id: str
    order_request_id: str | None
    trade_order_id: str
    client_code: str
    created_at: ReportTime | None
    status: int
    status_info: int | None
    ticker: str
    class_code: str
    lot_size: int
    direction: int
    time_in_force: int
    order_type: int
    initial_order_price: OrderMoney | None
    order_price: OrderMoney | None
    amount: OrderMoney | None
    executed_order_price: OrderMoney | None
    currency: str
    lots_requested: int
    lots_executed: int
    lots_left: int
    lots_cancelled: int
    marker: int | None
    trades: tuple[AccountTrade, ...]
    completion_time: ReportTime | None
    exchange: str
    instrument_uid: str


@dataclass(frozen=True, repr=False)
class AccountStopUpdate:
    account_id: str
    stop_order_id: str
    created_at: ReportTime | None
    direction: int
    price: OrderMoney | None
    stop_price: OrderMoney | None
    order_type: int
    instrument_uid: str
    ticker: str
    class_code: str
    status: int


def _valid_id(value):
    return (isinstance(value, str) and 1 <= len(value) <= 256
            and all(char.isprintable() and not char.isspace() for char in value))


def _required_id(value):
    if not _valid_id(value):
        raise MarketStreamError("invalid private stream identity")
    return value


def _optional_time(row, name):
    return _time(row, name) if row.HasField(name) else None


def _money(row, name):
    if not row.HasField(name):
        return None
    value = getattr(row, name)
    return OrderMoney(money_value_to_decimal(value), value.currency)


def _trades(rows):
    result = []
    for row in rows:
        if row.quantity <= 0:
            raise MarketStreamError("invalid private trade quantity")
        result.append(AccountTrade(
            _required_id(row.trade_id), _optional_time(row, "date_time"),
            quotation_to_decimal(row.price) if row.HasField("price") else None, row.quantity))
    return tuple(result)


class _AccountStream(_PullStream):
    def __init__(self, call, account_id, max_messages, *, orders):
        super().__init__(call, (account_id,), max_messages)
        self._account_id = account_id
        self._orders = orders

    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscription":
            ack = response.subscription
            if (self._confirmed or ack.status != 1 or ack.HasField("error")
                    or tuple(ack.accounts) != (self._account_id,)):
                # Provider error detail can contain account data; do not expose it.
                raise MarketStreamError("private subscription not acknowledged for selected account")
            self._accept_stream_id(ack.stream_id)
            self._confirmed[self._account_id] = _required_id(ack.tracking_id)
            return AccountStreamReady(self._account_id, ack.stream_id, ack.tracking_id)
        if variant == "ping":
            ping = response.ping
            self._accept_stream_id(ping.stream_id)
            return AccountStreamPing(ping.stream_id, _time(ping), _optional_time(ping, "ping_request_time"))
        allowed = ("order_state", "stop_order_state") if self._orders else ("order_trades",)
        if variant not in allowed:
            raise MarketStreamError("unexpected private stream payload")
        row = getattr(response, variant)
        if not self._confirmed or row.account_id != self._account_id:
            raise MarketStreamError("private event before acknowledgement or outside selected account")
        if variant == "order_trades":
            return AccountTrades(row.account_id, _required_id(row.order_id),
                                 _optional_time(row, "created_at"), int(row.direction),
                                 row.figi, _required_id(row.instrument_uid), _trades(row.trades))
        if variant == "stop_order_state":
            return AccountStopUpdate(row.account_id, _required_id(row.stop_order_id),
                                     _optional_time(row, "created_at"), int(row.direction),
                                     _money(row, "price"), _money(row, "stop_price"), int(row.order_type),
                                     _required_id(row.instrument_uid), row.ticker, row.class_code, int(row.status))
        if min(row.lot_size, row.lots_requested, row.lots_executed, row.lots_left, row.lots_cancelled) < 0:
            raise MarketStreamError("negative private order lot count")
        return AccountOrderUpdate(
            row.account_id, _required_id(row.order_id),
            row.order_request_id if row.HasField("order_request_id") else None,
            _required_id(row.trade_order_id), row.client_code, _optional_time(row, "created_at"),
            int(row.execution_report_status), int(row.status_info) if row.HasField("status_info") else None,
            row.ticker, row.class_code, row.lot_size, int(row.direction), int(row.time_in_force),
            int(row.order_type), _money(row, "initial_order_price"), _money(row, "order_price"),
            _money(row, "amount"), _money(row, "executed_order_price"), row.currency,
            row.lots_requested, row.lots_executed, row.lots_left, row.lots_cancelled,
            int(row.marker) if row.HasField("marker") else None, _trades(row.trades),
            _optional_time(row, "completion_time"), row.exchange, _required_id(row.instrument_uid))


@contextmanager
def _open(settings, account_id, duration_seconds, ping_delay_ms, max_messages, *, orders):
    if not _valid_id(account_id):
        raise ValueError("one explicit account ID required")
    # Conservative common interval (5–60 s), inside both pinned contracts.
    timeout = _validate_stream(settings, (account_id,), duration_seconds, ping_delay_ms, max_messages)
    if orders:
        request = orders_pb2.OrderStateStreamRequest(accounts=[account_id], ping_delay_millis=ping_delay_ms)
    else:
        request = orders_pb2.TradesStreamRequest(accounts=[account_id], ping_delay_ms=ping_delay_ms)
    with _transport.create_channel(options=[("grpc.enable_retries", 0)]) as channel:
        stub = orders_pb2_grpc.OrdersStreamServiceStub(channel)
        rpc = stub.OrderStateStream if orders else stub.TradesStream
        call = rpc(request, metadata=_transport.get_metadata(settings.token), timeout=timeout)
        try:
            stream = _AccountStream(call, account_id, max_messages, orders=orders)
        except BaseException:
            call.cancel()
            raise
        try:
            yield stream
        finally:
            stream.close()


@contextmanager
def open_account_order_stream(settings: Settings, account_id: str, *,
                              duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                              max_messages: int = MAX_STREAM_MESSAGES):
    """Observe ordinary and stop-order events, not a complete account ledger."""
    with _open(settings, account_id, duration_seconds, ping_delay_ms, max_messages, orders=True) as stream:
        yield stream


@contextmanager
def open_account_trade_stream(settings: Settings, account_id: str, *,
                              duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                              max_messages: int = MAX_STREAM_MESSAGES):
    """Observe executions (quantity in pieces), not a complete account ledger."""
    with _open(settings, account_id, duration_seconds, ping_delay_ms, max_messages, orders=False) as stream:
        yield stream
