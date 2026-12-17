from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event

import grpc
import pytest
from t_tech.invest.grpc import orders_pb2 as pb

from tinvest_devkit import _transport
from tinvest_devkit.account_stream import (
    AccountOrderUpdate, AccountStopUpdate, AccountStreamPing, AccountStreamReady, AccountTrades,
    open_account_order_stream, open_account_trade_stream,
)
from tinvest_devkit.config import Settings
from tinvest_devkit.market_stream import MarketStreamError, StreamState

ACCOUNT = "synthetic-account"
SETTINGS = Settings(token="synthetic-account-token")


def response(orders=True):
    return pb.OrderStateStreamResponse() if orders else pb.TradesStreamResponse()


def ack(orders=True, accounts=(ACCOUNT,), status=1):
    event = response(orders)
    event.subscription.accounts.extend(accounts)
    event.subscription.status = status
    event.subscription.stream_id = "stream"
    event.subscription.tracking_id = "tracking"
    return event


def order():
    event = response()
    row = event.order_state
    row.account_id = ACCOUNT
    row.order_id = "internal-or-exchange"
    row.trade_order_id = "trade-order"
    row.instrument_uid = "uid"
    row.client_code = "synthetic-client-code"
    row.created_at.nanos = 123456789
    row.execution_report_status = 5
    row.status_info = 0
    row.marker = 0
    row.order_request_id = ""
    row.lot_size = 10
    row.lots_requested, row.lots_executed, row.lots_left, row.lots_cancelled = 5, 1, 0, 4
    row.order_price.units, row.order_price.nano, row.order_price.currency = 9007199254740993, 1, "rub"
    row.amount.SetInParent()
    trade = row.trades.add(trade_id="trade", quantity=10)
    trade.price.units = 3
    trade.date_time.nanos = 987654321
    row.trades.add().CopyFrom(trade)
    return event


def stop():
    event = response()
    row = event.stop_order_state
    row.account_id = ACCOUNT
    row.stop_order_id = "stop"
    row.instrument_uid = "uid"
    row.stop_price.SetInParent()
    return event


def execution():
    event = response(False)
    row = event.order_trades
    row.account_id = ACCOUNT
    row.order_id = "order"
    row.instrument_uid = "uid"
    row.created_at.nanos = 123456789
    trade = row.trades.add(trade_id="trade", quantity=11)
    trade.price.units = 2
    trade.date_time.nanos = 1
    row.trades.add().CopyFrom(trade)
    return event


@pytest.fixture
def wire(monkeypatch):
    messages = {"OrderStateStream": [], "TradesStream": []}
    calls, opened = [], []
    release = Event()
    def handler(method):
        def respond(request, context):
            calls.append((method, request, dict(context.invocation_metadata()), context.time_remaining()))
            yield from messages[method]
            if context.is_active():
                context.add_callback(release.set)
                release.wait(5)
        return respond
    pool = ThreadPoolExecutor(max_workers=1)
    server = grpc.server(pool)
    service = pb.DESCRIPTOR.services_by_name["OrdersStreamService"]
    server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(service.full_name, {
        "OrderStateStream": grpc.unary_stream_rpc_method_handler(
            handler("OrderStateStream"), request_deserializer=pb.OrderStateStreamRequest.FromString,
            response_serializer=pb.OrderStateStreamResponse.SerializeToString),
        "TradesStream": grpc.unary_stream_rpc_method_handler(
            handler("TradesStream"), request_deserializer=pb.TradesStreamRequest.FromString,
            response_serializer=pb.TradesStreamResponse.SerializeToString),
    }),))
    port = server.add_insecure_port("127.0.0.1:0")
    assert port
    server.start()
    original = grpc.insecure_channel
    def connect(*, options):
        assert ("grpc.enable_retries", 0) in options
        channel = original(f"127.0.0.1:{port}", options=options)
        opened.append(channel)
        return channel
    def forbidden(*args, **kwargs):
        pytest.fail("unexpected production connection")
    monkeypatch.setattr(grpc, "secure_channel", forbidden)
    monkeypatch.setattr(_transport, "create_channel", connect)
    try:
        yield messages, calls, opened
    finally:
        release.set()
        for channel in opened:
            channel.close()
        assert server.stop(0).wait(timeout=5)
        pool.shutdown(wait=True)


def test_order_and_stop_wire_preserve_identity_presence_and_pieces(wire):
    messages, calls, opened = wire
    heartbeat = response()
    heartbeat.ping.stream_id = "stream"
    heartbeat.ping.time.SetInParent()
    heartbeat.ping.ping_request_time.nanos = 1
    messages["OrderStateStream"].extend([heartbeat, ack(), order(), stop()])
    with open_account_order_stream(SETTINGS, ACCOUNT, duration_seconds=5) as stream:
        assert stream.state is StreamState.SUBSCRIBING
        ping = next(stream)
        assert isinstance(ping, AccountStreamPing) and ping.ping_request_time.nanos == 1
        assert stream.state is StreamState.SUBSCRIBING
        assert isinstance(next(stream), AccountStreamReady)
        assert stream.state is StreamState.ACKNOWLEDGED
        item, stop_item = next(stream), next(stream)
        assert isinstance(item, AccountOrderUpdate) and isinstance(stop_item, AccountStopUpdate)
        assert item.reported_order_id == "internal-or-exchange" and item.trade_order_id == "trade-order"
        assert item.order_request_id == "" and item.status_info == item.marker == 0
        assert item.created_at.nanos == 123456789 and item.completion_time is None
        assert item.order_price.value == Decimal("9007199254740993.000000001")
        assert item.order_price.currency == "rub" and item.amount.value == Decimal(0)
        assert item.initial_order_price is None and item.executed_order_price is None
        assert len(item.trades) == 2 and item.trades[0] == item.trades[1]
        assert item.trades[0].quantity_pieces == 10 and item.trades[0].time.nanos == 987654321
        assert item.lots_executed == 1 and item.lots_cancelled == 4 and item.status == 5
        assert stop_item.stop_price.value == Decimal(0) and stop_item.price is None
        assert ACCOUNT not in repr(item) and item.client_code not in repr(item)
    assert stream.state is StreamState.CLOSED and len(calls) == 1
    method, request, metadata, timeout = calls[0]
    assert method == "OrderStateStream" and list(request.accounts) == [ACCOUNT]
    assert request.ping_delay_millis == 5000 and timeout > 0
    assert metadata["authorization"] == "Bearer synthetic-account-token"
    with pytest.raises(ValueError):
        opened[0].unary_unary("/unused")(b"", timeout=0.1)


def test_execution_wire_pieces_not_lots(wire):
    messages, calls, _ = wire
    messages["TradesStream"].extend([ack(False), execution()])
    with open_account_trade_stream(SETTINGS, ACCOUNT, duration_seconds=5) as stream:
        assert isinstance(next(stream), AccountStreamReady)
        item = next(stream)
        assert isinstance(item, AccountTrades) and item.created_at.nanos == 123456789
        assert len(item.trades) == 2 and item.trades[0].quantity_pieces == 11
        assert item.trades[0].time.nanos == 1 and item.trades[0].price == Decimal(2)
        assert not hasattr(item.trades[0], "quantity_lots")
    assert len(calls) == 1
    assert calls[0][0] == "TradesStream" and calls[0][1].ping_delay_ms == 5000
    assert list(calls[0][1].accounts) == [ACCOUNT]


@pytest.mark.parametrize("case", ["early", "foreign", "all-accounts", "duplicate-ack", "rejected",
                                  "error-detail", "wrong-stream", "negative-lots", "bad-trade"])
def test_account_stream_rejects_bad_wire_without_private_diagnostics(wire, case):
    messages, _, _ = wire
    if case == "early":
        messages["OrderStateStream"].append(order())
    elif case == "all-accounts":
        messages["OrderStateStream"].append(ack(accounts=(ACCOUNT, "foreign-private")))
    elif case == "rejected":
        messages["OrderStateStream"].append(ack(status=13))
    elif case == "error-detail":
        event = ack()
        event.subscription.error.message = "foreign-private"
        messages["OrderStateStream"].append(event)
    else:
        messages["OrderStateStream"].append(ack())
        event = order()
        if case == "foreign":
            event.order_state.account_id = "foreign-private"
        elif case == "duplicate-ack":
            event = ack()
        elif case == "wrong-stream":
            event = response()
            event.ping.stream_id = "other"
            event.ping.time.SetInParent()
        elif case == "negative-lots":
            event.order_state.lots_cancelled = -1
        else:
            event.order_state.trades[0].quantity = 0
        messages["OrderStateStream"].append(event)
    with open_account_order_stream(SETTINGS, ACCOUNT, duration_seconds=5) as stream:
        if case not in ("early", "all-accounts", "rejected", "error-detail"):
            next(stream)
        with pytest.raises(MarketStreamError) as error:
            next(stream)
        assert "foreign-private" not in str(error.value)
        assert stream.state is StreamState.CLOSED


def test_foreign_execution_rejected(wire):
    messages, _, _ = wire
    event = execution()
    event.order_trades.account_id = "different"
    messages["TradesStream"].extend([ack(False), event])
    with open_account_trade_stream(SETTINGS, ACCOUNT, duration_seconds=5) as stream:
        next(stream)
        with pytest.raises(MarketStreamError, match="outside selected"):
            next(stream)


@pytest.mark.parametrize("account", ["", " ", "bad\x00id", (), None])
def test_no_implicit_all_accounts(monkeypatch, account):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid account reached network")
    monkeypatch.setattr(_transport, "create_channel", forbidden)
    with pytest.raises(ValueError):
        with open_account_trade_stream(SETTINGS, account):
            pytest.fail("invalid account subscribed")
