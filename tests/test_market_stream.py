from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event

import grpc
import pytest
from t_tech.invest.grpc import marketdata_pb2 as pb

from tinvest_devkit import _transport
from tinvest_devkit.config import Settings
from tinvest_devkit.market_stream import (
    MarketStreamError, PriceStreamReady, PriceStreamPing, StreamLastPrice, open_last_price_stream,
)

SETTINGS = Settings(token="synthetic-stream-token")
UID = "synthetic-uid"


def ack(uid=UID, status=1, action=1):
    response = pb.MarketDataResponse()
    response.subscribe_last_price_response.last_price_subscriptions.add(
        instrument_uid=uid, stream_id="stream", subscription_id="sub-" + uid,
        subscription_status=status, subscription_action=action)
    return response


def price(uid=UID):
    response = pb.MarketDataResponse()
    row = response.last_price
    row.instrument_uid = uid
    row.price.units = 9007199254740993
    row.price.nano = 1
    row.time.nanos = 123456789
    row.last_price_type = 1
    return response


def ping():
    response = pb.MarketDataResponse()
    response.ping.stream_id = "stream"
    response.ping.time.SetInParent()
    return response


@pytest.fixture
def stream_server(monkeypatch):
    messages, calls, opened = [], [], []
    release = Event()
    def respond(request, context):
        calls.append((request, dict(context.invocation_metadata()), context.time_remaining()))
        yield from messages
        if context.is_active():
            release.wait(5)
    server = grpc.server(ThreadPoolExecutor(max_workers=1))
    service = pb.DESCRIPTOR.services_by_name["MarketDataStreamService"]
    server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(service.full_name, {
        "MarketDataServerSideStream": grpc.unary_stream_rpc_method_handler(
            respond, request_deserializer=pb.MarketDataServerSideStreamRequest.FromString,
            response_serializer=pb.MarketDataResponse.SerializeToString)}),))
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
        pytest.fail("unexpected secure connection")
    monkeypatch.setattr(grpc, "secure_channel", forbidden)
    monkeypatch.setattr(_transport, "create_channel", connect)
    try:
        yield messages, calls, opened
    finally:
        release.set()
        for channel in opened:
            channel.close()
        assert server.stop(0).wait(timeout=5)


def test_stream_wire_subscription_price_ping_close(stream_server):
    messages, calls, opened = stream_server
    messages.extend([ack(), ping(), price()])
    with open_last_price_stream(SETTINGS, (UID,), duration_seconds=5) as stream:
        ready, heartbeat, item = next(stream), next(stream), next(stream)
        assert isinstance(ready, PriceStreamReady)
        assert ready.subscriptions[0].instrument_uid == UID
        assert isinstance(heartbeat, PriceStreamPing)
        assert isinstance(item, StreamLastPrice)
        assert item.price == Decimal("9007199254740993.000000001")
        assert item.time.nanos == 123456789
    assert len(calls) == 1
    request, metadata, timeout = calls[0]
    assert request.subscribe_last_price_request.subscription_action == 1
    assert [i.instrument_id for i in request.subscribe_last_price_request.instruments] == [UID]
    assert request.ping_settings.ping_delay_ms == 5000
    assert metadata["authorization"] == "Bearer synthetic-stream-token" and timeout > 0
    with pytest.raises(RuntimeError, match="closed"):
        next(stream)
    with pytest.raises(ValueError):
        opened[0].unary_unary("/unused")(b"", timeout=0.1)


@pytest.mark.parametrize("case", ["early", "wrong", "rejected", "action", "duplicate", "absent", "variant"])
def test_stream_rejects_bad_wire(stream_server, case):
    messages, _, _ = stream_server
    if case == "early":
        messages.append(price())
    elif case == "wrong":
        messages.append(ack("different"))
    elif case == "rejected":
        messages.append(ack(status=2))
    elif case == "action":
        messages.append(ack(action=2))
    elif case == "duplicate":
        messages.extend([ack(), ack()])
    elif case == "absent":
        row = price()
        row.last_price.ClearField("price")
        messages.extend([ack(), row])
    else:
        messages.append(pb.MarketDataResponse())
    with open_last_price_stream(SETTINGS, (UID,), duration_seconds=5) as stream:
        if case in ("duplicate", "absent"):
            next(stream)
        with pytest.raises(MarketStreamError):
            next(stream)


def test_fragmented_ack_and_budget(stream_server):
    messages, _, _ = stream_server
    messages.extend([ack(), ack("second"), price()])
    with open_last_price_stream(SETTINGS, (UID, "second"), max_messages=2) as stream:
        assert len(next(stream).subscriptions) == 2
        with pytest.raises(MarketStreamError, match="budget"):
            next(stream)


def test_deadline_is_visible_not_silent_reconnect(stream_server):
    messages, calls, _ = stream_server
    messages.append(ack())
    with open_last_price_stream(SETTINGS, (UID,), duration_seconds=1) as stream:
        assert isinstance(next(stream), PriceStreamReady)
        with pytest.raises(MarketStreamError, match="DEADLINE_EXCEEDED"):
            next(stream)
    assert len(calls) == 1


@pytest.mark.parametrize("uids,kwargs", [
    ((), {}), ((UID, UID), {}), (("bad uid",), {}),
    ((UID,), {"duration_seconds": float("inf")}), ((UID,), {"duration_seconds": 3601}),
    ((UID,), {"ping_delay_ms": 4999}), ((UID,), {"max_messages": True}),
])
def test_bad_stream_parameters_no_network(monkeypatch, uids, kwargs):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid inputs reached network")
    monkeypatch.setattr(_transport, "create_channel", forbidden)
    with pytest.raises(ValueError):
        with open_last_price_stream(SETTINGS, uids, **kwargs):
            pytest.fail("invalid stream opened")



def book_ack(uid=UID, depth=10, source=1):
    response = pb.MarketDataResponse()
    response.subscribe_order_book_response.order_book_subscriptions.add(
        instrument_uid=uid, stream_id="stream", subscription_id="sub-" + uid,
        subscription_status=1, subscription_action=1, depth=depth, order_book_type=source)
    return response


def book():
    response = pb.MarketDataResponse()
    row = response.orderbook
    row.instrument_uid = UID
    row.depth = 10
    row.order_book_type = 1
    row.is_consistent = True
    row.time.nanos = 123456789
    row.bids.add(quantity=7).price.units = 100
    row.asks.add(quantity=4).price.units = 101
    row.limit_up.SetInParent()
    return response


def test_book_stream_filters_and_presence(stream_server):
    from tinvest_devkit.market_stream import (
        BookStreamReady, StreamOrderBook, StreamBookType, open_order_book_stream,
    )
    messages, calls, opened = stream_server
    messages.extend([book_ack(), ping(), book()])
    with open_order_book_stream(SETTINGS, (UID,), depth=10,
                                book_type=StreamBookType.EXCHANGE, duration_seconds=5) as stream:
        ready, heartbeat, item = next(stream), next(stream), next(stream)
        assert isinstance(ready, BookStreamReady) and ready.depth == 10
        assert isinstance(heartbeat, PriceStreamPing)
        assert isinstance(item, StreamOrderBook)
        assert item.time.nanos == 123456789 and item.book_type is StreamBookType.EXCHANGE
        assert item.bids[0].price == Decimal(100) and item.bids[0].quantity_lots == 7
        assert item.asks[0].price == Decimal(101) and item.asks[0].quantity_lots == 4
        assert item.limit_up == Decimal(0) and item.limit_down is None
    assert len(calls) == 1
    request = calls[0][0]
    assert not request.HasField("subscribe_last_price_request")
    assert request.subscribe_order_book_request.subscription_action == 1
    row = request.subscribe_order_book_request.instruments[0]
    assert (row.instrument_id, row.depth, row.order_book_type) == (UID, 10, 1)
    with pytest.raises(ValueError):
        opened[0].unary_unary("/unused")(b"", timeout=0.1)


@pytest.mark.parametrize("case", ["ack-depth", "ack-source", "early", "inconsistent",
                                  "wrong-depth", "wrong-source", "too-many", "absent-price",
                                  "negative-volume", "missing-time", "wrong-uid", "wrong-payload"])
def test_book_stream_invalid_wire(stream_server, case):
    from tinvest_devkit.market_stream import StreamBookType, open_order_book_stream
    messages, _, _ = stream_server
    if case == "ack-depth":
        messages.append(book_ack(depth=20))
    elif case == "ack-source":
        messages.append(book_ack(source=3))
    elif case == "early":
        messages.append(book())
    else:
        messages.append(book_ack())
        response = book()
        row = response.orderbook
        if case == "inconsistent":
            row.is_consistent = False
        elif case == "wrong-depth":
            row.depth = 20
        elif case == "wrong-source":
            row.order_book_type = 3
        elif case == "too-many":
            for _ in range(10):
                row.bids.add(quantity=1).price.units = 100
        elif case == "absent-price":
            row.bids[0].ClearField("price")
        elif case == "negative-volume":
            row.bids[0].quantity = -1
        elif case == "missing-time":
            row.ClearField("time")
        elif case == "wrong-uid":
            row.instrument_uid = "wrong"
        else:
            response = price()
        messages.append(response)
    with open_order_book_stream(SETTINGS, (UID,), depth=10,
                                book_type=StreamBookType.EXCHANGE, duration_seconds=5) as stream:
        if case not in ("ack-depth", "ack-source", "early"):
            next(stream)
        with pytest.raises(MarketStreamError):
            next(stream)


@pytest.mark.parametrize("kwargs", [{"depth": 2}, {"depth": True}, {"book_type": 1}])
def test_bad_book_parameters_no_network(monkeypatch, kwargs):
    from tinvest_devkit.market_stream import open_order_book_stream
    def forbidden(*args, **kwargs):
        pytest.fail("invalid inputs reached network")
    monkeypatch.setattr(_transport, "create_channel", forbidden)
    with pytest.raises(ValueError):
        with open_order_book_stream(SETTINGS, (UID,), **kwargs):
            pytest.fail("invalid stream opened")
