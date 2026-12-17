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
            context.add_callback(release.set)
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



def trade_ack(source=3):
    response = pb.MarketDataResponse()
    payload = response.subscribe_trades_response
    payload.trade_source = source
    payload.trade_subscriptions.add(instrument_uid=UID, stream_id="stream", subscription_id="sub",
                                    subscription_action=1, subscription_status=1)
    return response


def trade(source=1):
    response = pb.MarketDataResponse()
    row = response.trade
    row.instrument_uid = UID
    row.trade_source = source
    row.price.units = 10
    row.quantity = 2
    row.direction = 1
    row.time.nanos = 123456789
    return response


def test_trade_stream_preserves_equal_anonymous_events(stream_server):
    from tinvest_devkit.market_stream import TradeStreamReady, StreamTrade, open_trade_stream
    messages, calls, _ = stream_server
    messages.extend([trade_ack(), trade(), trade(), trade(2)])
    with open_trade_stream(SETTINGS, (UID,), duration_seconds=5) as stream:
        assert isinstance(next(stream), TradeStreamReady)
        first, second, dealer = next(stream), next(stream), next(stream)
        assert isinstance(first, StreamTrade) and first == second
        assert first.price == Decimal(10) and first.quantity_lots == 2
        assert first.time.nanos == 123456789 and dealer.source == 2
    request = calls[0][0].subscribe_trades_request
    assert request.trade_source == 3 and not request.with_open_interest


@pytest.mark.parametrize("case", ["ack-source", "open-interest", "wrong-source", "zero-lots",
                                  "absent-price", "absent-time"])
def test_trade_invalid_wire(stream_server, case):
    from tinvest_devkit.market_stream import open_trade_stream
    from tinvest_devkit.market_history import TradeSource
    messages, _, _ = stream_server
    ack = trade_ack(1)
    if case == "ack-source":
        ack.subscribe_trades_response.trade_source = 3
    elif case == "open-interest":
        ack.subscribe_trades_response.trade_subscriptions[0].with_open_interest = True
    messages.append(ack)
    response = trade()
    row = response.trade
    if case == "wrong-source":
        row.trade_source = 2
    elif case == "zero-lots":
        row.quantity = 0
    elif case == "absent-price":
        row.ClearField("price")
    elif case == "absent-time":
        row.ClearField("time")
    messages.append(response)
    with open_trade_stream(SETTINGS, (UID,), source=TradeSource.EXCHANGE, duration_seconds=5) as stream:
        if case not in ("ack-source", "open-interest"):
            next(stream)
        with pytest.raises(MarketStreamError):
            next(stream)


def candle_ack(source=3):
    response = pb.MarketDataResponse()
    response.subscribe_candles_response.candles_subscriptions.add(
        instrument_uid=UID, stream_id="stream", subscription_id="sub",
        subscription_action=1, subscription_status=1, interval=1,
        waiting_close=True, candle_source_type=source)
    return response


def candle(source=2):
    response = pb.MarketDataResponse()
    row = response.candle
    row.instrument_uid = UID
    row.interval = 1
    row.candle_source_type = source
    row.time.seconds = 60
    row.last_trade_ts.seconds = 119
    row.last_trade_ts.nanos = 123456789
    row.open.units, row.high.units, row.low.units, row.close.units = 10, 12, 9, 11
    row.volume = 6
    row.volume_buy = 4
    row.volume_sell = 2
    return response


def test_candle_request_and_event_enums_differ(stream_server):
    from tinvest_devkit.market_stream import (
        CandleRequestSource, CandleEventSource, CandleStreamReady, StreamCandle, open_candle_stream,
    )
    messages, calls, _ = stream_server
    messages.extend([candle_ack(), candle(), candle(1)])
    with open_candle_stream(SETTINGS, (UID,), source=CandleRequestSource.INCLUDE_WEEKEND,
                            duration_seconds=5) as stream:
        ready, dealer, exchange = next(stream), next(stream), next(stream)
        assert isinstance(ready, CandleStreamReady) and ready.waiting_close
        assert isinstance(dealer, StreamCandle) and dealer.source is CandleEventSource.DEALER_WEEKEND
        assert exchange.source is CandleEventSource.EXCHANGE
        assert dealer.high == Decimal(12) and dealer.low == Decimal(9)
        assert dealer.last_trade_time.nanos == 123456789 and dealer.volume_lots == 6
    payload = calls[0][0].subscribe_candles_request
    assert payload.HasField("candle_source_type") and payload.candle_source_type == 3
    assert payload.instruments[0].interval == 1 and payload.waiting_close


@pytest.mark.parametrize("case", ["ack-absent-source", "ack-interval", "ack-wait", "wrong-source",
                                  "wrong-interval", "absent-ohlc", "bad-ohlc", "negative-volume",
                                  "invalid-time", "earlier-last"])
def test_candle_invalid_wire(stream_server, case):
    from tinvest_devkit.market_stream import open_candle_stream
    messages, _, _ = stream_server
    ack = candle_ack(1)
    subscription = ack.subscribe_candles_response.candles_subscriptions[0]
    if case == "ack-absent-source":
        subscription.ClearField("candle_source_type")
    elif case == "ack-interval":
        subscription.interval = 2
    elif case == "ack-wait":
        subscription.waiting_close = False
    messages.append(ack)
    response = candle(1)
    row = response.candle
    if case == "wrong-source":
        row.candle_source_type = 2
    elif case == "wrong-interval":
        row.interval = 2
    elif case == "absent-ohlc":
        row.ClearField("low")
    elif case == "bad-ohlc":
        row.high.units = 1
    elif case == "negative-volume":
        row.volume_sell = -1
    elif case == "invalid-time":
        row.time.nanos = -1
    elif case == "earlier-last":
        row.last_trade_ts.seconds = 59
    messages.append(response)
    with open_candle_stream(SETTINGS, (UID,), duration_seconds=5) as stream:
        if not case.startswith("ack-"):
            next(stream)
        with pytest.raises(MarketStreamError):
            next(stream)


@pytest.mark.parametrize("kind,kwargs", [
    ("trade", {"source": 1}), ("candle", {"source": 1}),
    ("candle", {"interval": 1}), ("candle", {"waiting_close": 1}),
])
def test_bad_trade_candle_parameters_no_network(monkeypatch, kind, kwargs):
    from tinvest_devkit.market_stream import open_trade_stream, open_candle_stream
    def forbidden(*args, **kwargs):
        pytest.fail("invalid inputs reached network")
    monkeypatch.setattr(_transport, "create_channel", forbidden)
    opener = open_trade_stream if kind == "trade" else open_candle_stream
    with pytest.raises(ValueError):
        with opener(SETTINGS, (UID,), **kwargs):
            pytest.fail("invalid stream opened")



def status_ack(uid=UID):
    response = pb.MarketDataResponse()
    response.subscribe_info_response.info_subscriptions.add(
        instrument_uid=uid, stream_id="stream", subscription_id="sub-" + uid,
        subscription_action=1, subscription_status=1)
    return response


def status_event(uid=UID):
    response = pb.MarketDataResponse()
    row = response.trading_status
    row.instrument_uid = uid
    row.trading_status = 5
    row.limit_order_available_flag = True
    row.time.nanos = 123456789
    return response


def test_status_stream_wire_and_lifecycle(stream_server):
    from tinvest_devkit.market_stream import (
        StatusStreamReady, StreamTradingStatus, StreamState, open_trading_status_stream,
    )
    messages, calls, opened = stream_server
    messages.extend([ping(), status_ack(), status_event()])
    with open_trading_status_stream(SETTINGS, (UID,), duration_seconds=5) as stream:
        assert stream.state is StreamState.SUBSCRIBING
        assert isinstance(next(stream), PriceStreamPing)
        assert stream.state is StreamState.SUBSCRIBING
        assert isinstance(next(stream), StatusStreamReady)
        assert stream.state is StreamState.ACKNOWLEDGED
        item = next(stream)
        assert isinstance(item, StreamTradingStatus)
        assert item.trading_status == 5 and item.limit_order_available
        assert not item.market_order_available and item.time.nanos == 123456789
        assert not hasattr(item, "api_trade_available")
    assert stream.state is StreamState.CLOSED
    assert len(calls) == 1
    request = calls[0][0]
    assert request.subscribe_info_request.subscription_action == 1
    assert [row.instrument_id for row in request.subscribe_info_request.instruments] == [UID]
    with pytest.raises(ValueError):
        opened[0].unary_unary("/unused")(b"", timeout=0.1)


@pytest.mark.parametrize("case", ["early", "wrong-uid", "absent-time", "wrong-variant",
                                  "wrong-stream", "rejected"])
def test_status_stream_invalid_wire_closes(stream_server, case):
    from tinvest_devkit.market_stream import StreamState, open_trading_status_stream
    messages, _, _ = stream_server
    if case == "early":
        messages.append(status_event())
    elif case == "rejected":
        response = status_ack()
        response.subscribe_info_response.info_subscriptions[0].subscription_status = 2
        messages.append(response)
    else:
        messages.append(status_ack())
        response = status_event()
        if case == "wrong-uid":
            response.trading_status.instrument_uid = "wrong"
        elif case == "absent-time":
            response.trading_status.ClearField("time")
        elif case == "wrong-variant":
            response = price()
        else:
            response = ping()
            response.ping.stream_id = "wrong"
        messages.append(response)
    with open_trading_status_stream(SETTINGS, (UID,), duration_seconds=5) as stream:
        if case not in ("early", "rejected"):
            next(stream)
        with pytest.raises(MarketStreamError):
            next(stream)
        assert stream.state is StreamState.CLOSED


def test_price_stream_state_on_deadline(stream_server):
    from tinvest_devkit.market_stream import StreamState
    messages, _, _ = stream_server
    messages.append(ack())
    with open_last_price_stream(SETTINGS, (UID,), duration_seconds=1) as stream:
        assert stream.state is StreamState.SUBSCRIBING
        next(stream)
        assert stream.state is StreamState.ACKNOWLEDGED
        with pytest.raises(MarketStreamError, match="DEADLINE_EXCEEDED"):
            next(stream)
        assert stream.state is StreamState.CLOSED



@pytest.mark.parametrize("kind", ["price", "book"])
def test_recovery_wire_reopens_after_deadline(stream_server, monkeypatch, kind):
    from tinvest_devkit import market_recovery as recovery
    from tinvest_devkit.market_stream import StreamBookType
    messages, calls, opened = stream_server
    if kind == "price":
        messages.extend([ack(), price()])
        opener, kwargs = recovery.open_recovering_last_price_stream, {}
    else:
        messages.extend([book_ack(), book()])
        opener = recovery.open_recovering_order_book_stream
        kwargs = dict(depth=10, book_type=StreamBookType.EXCHANGE)
    # Only the backoff is shortened; actual first RPC deadline is observed.
    monkeypatch.setattr(recovery, "sleep", lambda seconds: None)
    with opener(SETTINGS, (UID,), duration_seconds=1, max_sessions=2, **kwargs) as events:
        assert next(events).generation == 1
        assert next(events).generation == 1
        gap = next(events)
        assert gap == recovery.SnapshotSessionGap(1, "DEADLINE_EXCEEDED", True)
        with pytest.raises(ValueError):
            opened[0].unary_unary("/unused")(b"", timeout=0.1)
        # Release the synthetic server's first handler before a second RPC.
        # The fixture has a single worker, so a second call uses a separate
        # channel but waits for that handler. See the release-on-cancel guard.
        assert next(events).generation == 2
        assert next(events).generation == 2
    assert len(calls) == len(opened) == 2
    for channel in opened:
        with pytest.raises(ValueError):
            channel.unary_unary("/unused")(b"", timeout=0.1)



def test_snapshot_view_wire_gap_and_context_invalidation(stream_server, monkeypatch):
    from tinvest_devkit import snapshot_view as view
    from tinvest_devkit import market_recovery as recovery
    messages, calls, opened = stream_server
    messages.extend([ack(), price()])
    monkeypatch.setattr(recovery, "sleep", lambda seconds: None)
    monkeypatch.setattr(view, "time_ns", lambda: 1_000_000_000)
    monkeypatch.setattr(view, "monotonic_ns", lambda: 100)
    with view.open_last_price_view(SETTINGS, (UID,), duration_seconds=1, max_sessions=2) as snapshot:
        next(snapshot)
        next(snapshot)
        result = snapshot.read(UID, price_type=1, max_age_ns=1_000_000_000)
        assert result.status is view.SnapshotStatus.OBSERVED_WITHIN_AGE_LIMIT
        assert result.value.time.nanos == 123456789
        assert isinstance(next(snapshot), recovery.SnapshotSessionGap)
        assert snapshot.read(UID, price_type=1, max_age_ns=1_000_000_000).value is None
        next(snapshot)
        assert snapshot.read(UID, price_type=1, max_age_ns=1_000_000_000).status is view.SnapshotStatus.MISSING
        next(snapshot)
        assert snapshot.read(UID, price_type=1, max_age_ns=1_000_000_000).generation == 2
    assert len(calls) == len(opened) == 2
    assert snapshot.read(UID, price_type=1, max_age_ns=1_000_000_000).status is view.SnapshotStatus.CLOSED
