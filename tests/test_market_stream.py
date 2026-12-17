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
