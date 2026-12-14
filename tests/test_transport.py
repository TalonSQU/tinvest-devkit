"""Pinned SDK integration against a loopback-only synthetic gRPC server."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event

import grpc
import pytest
import sentry_sdk
from t_tech.invest import CandleInterval, GetOperationsByCursorRequest, InstrumentIdType
from t_tech.invest.exceptions import RequestError
from t_tech.invest.grpc import instruments_pb2, marketdata_pb2, operations_pb2, users_pb2

from tinvest_devkit import _transport
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import Settings


@pytest.fixture
def local_broker(monkeypatch):
    calls = []
    channels = []
    behavior = []
    responses = {}
    release = Event()

    def forbid(*args, **kwargs):
        pytest.fail("unexpected SDK telemetry initialization or capture")

    monkeypatch.setattr(sentry_sdk, "init", forbid)
    monkeypatch.setattr(sentry_sdk, "capture_exception", forbid)
    monkeypatch.setattr(grpc, "secure_channel", forbid)

    def handler(name, response_cls):
        def respond(request, context):
            calls.append((name, request, dict(context.invocation_metadata()),
                          context.time_remaining()))
            if behavior:
                action = behavior.pop(0)
                if action == "slow":
                    release.wait(5)
                else:
                    context.abort(action, "synthetic RPC failure")
            return responses.get(name, response_cls())
        return respond

    services = (
        (users_pb2, "UsersService", ("GetAccounts",)),
        (instruments_pb2, "InstrumentsService", ("GetInstrumentBy", "FindInstrument")),
        (marketdata_pb2, "MarketDataService", ("GetLastPrices", "GetCandles")),
        (operations_pb2, "OperationsService", ("GetOperationsByCursor",
                                               "GetPositions", "GetPortfolio")),
    )
    server = grpc.server(ThreadPoolExecutor(max_workers=2))
    for module, name, methods in services:
        desc = module.DESCRIPTOR.services_by_name[name]
        handlers = {}
        for method_name in methods:
            method = desc.methods_by_name[method_name]
            request_cls = getattr(module, method.input_type.name)
            response_cls = getattr(module, method.output_type.name)
            handlers[method_name] = grpc.unary_unary_rpc_method_handler(
                handler(method_name, response_cls),
                request_deserializer=request_cls.FromString,
                response_serializer=response_cls.SerializeToString,
            )
        server.add_generic_rpc_handlers((
            grpc.method_handlers_generic_handler(desc.full_name, handlers),
        ))
    port = server.add_insecure_port("127.0.0.1:0")
    assert port
    server.start()

    def create_local_channel(*, options):
        assert ("grpc.enable_retries", 0) in options
        channel = grpc.insecure_channel(f"127.0.0.1:{port}", options=options)
        channels.append(channel)
        grpc.channel_ready_future(channel).result(timeout=5)
        return channel

    monkeypatch.setattr(_transport, "create_channel", create_local_channel)
    try:
        yield calls, channels, behavior, release, responses
    finally:
        release.set()
        for channel in channels:
            channel.close()
        server.stop(0).wait(timeout=5)


def test_pinned_sdk_unary_contract_without_error_hub(local_broker):
    calls, channels, _, _, _ = local_broker
    with _transport.open_read_services("synthetic-token", timeout=5.0) as services:
        services.users.get_accounts()
        services.instruments.get_instrument_by(
            id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_UID, id="uid")
        services.instruments.find_instrument(query="SBER")
        services.market_data.get_last_prices(instrument_id=["uid"])
        services.market_data.get_candles(
            instrument_id="uid", from_=datetime(2026, 1, 1, tzinfo=timezone.utc),
            to=datetime(2026, 1, 2, tzinfo=timezone.utc),
            interval=CandleInterval.CANDLE_INTERVAL_DAY)
        services.operations.get_operations_by_cursor(
            GetOperationsByCursorRequest(account_id="synthetic-account", limit=1))
        services.operations.get_positions(account_id="synthetic-account")
        services.operations.get_portfolio(account_id="synthetic-account")
    assert [name for name, *_ in calls] == [
        "GetAccounts", "GetInstrumentBy", "FindInstrument", "GetLastPrices",
        "GetCandles", "GetOperationsByCursor", "GetPositions", "GetPortfolio",
    ]
    assert all(meta["authorization"] == "Bearer synthetic-token" and
               meta["x-app-name"] for _, _, meta, _ in calls)
    assert all(0 < deadline <= 5.1 for _, _, _, deadline in calls)
    assert calls[1][1].id == "uid"
    assert calls[2][1].query == "SBER"
    assert list(calls[3][1].instrument_id) == ["uid"]
    assert calls[4][1].instrument_id == "uid"
    assert all(request.account_id == "synthetic-account"
               for _, request, _, _ in calls[5:])
    # A closed underlying channel cannot make another RPC.
    with pytest.raises(ValueError):
        channels[0].unary_unary("/unused")(b"", timeout=0.1)


def test_default_client_retries_unavailable_only(local_broker):
    calls, _, behavior, _, _ = local_broker
    behavior.extend([grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.UNAVAILABLE])
    delays = []
    client = TInvestReadClient(Settings(token="synthetic", account_id=None),
                              sleep_func=delays.append)
    assert client.get_accounts() == []
    assert len(calls) == 3
    assert delays == [0.5, 1.0]
    assert all(0 < deadline <= 10.1 for _, _, _, deadline in calls)


def test_default_client_deadline_is_enforced_without_retry(local_broker):
    calls, _, behavior, release, _ = local_broker
    behavior.append("slow")
    delays = []
    client = TInvestReadClient(Settings(token="synthetic", account_id=None),
                              rpc_timeout_seconds=0.5, sleep_func=delays.append)
    try:
        with pytest.raises(RequestError) as error:
            client.get_accounts()
        assert error.value.code == grpc.StatusCode.DEADLINE_EXCEEDED
        assert len(calls) == 1
        assert delays == []
    finally:
        release.set()


@pytest.mark.parametrize("timeout", [0, -1, True, float("nan"), float("inf"), "10"])
def test_invalid_rpc_timeout_is_rejected(timeout):
    with pytest.raises(ValueError, match="finite and positive"):
        TInvestReadClient(Settings(token="synthetic", account_id=None),
                          rpc_timeout_seconds=timeout)


def test_deadline_interceptor_preserves_smaller_deadline_and_call_options():
    details = _transport._CallDetails("/rpc", 0.1, (("x", "y"),), None, True,
                                     grpc.Compression.Gzip)
    interceptor = _transport._DeadlineInterceptor(10.0)
    forwarded, request = interceptor.intercept_unary_unary(
        lambda call, value: (call, value), details, object())
    assert forwarded == details
    assert request is not None


def test_resolution_from_real_protobuf_short_and_full_card(local_broker):
    from decimal import Decimal
    from tinvest_devkit.models import InstrumentCandidate
    from tinvest_devkit.client import InstrumentResolutionError

    calls, channels, _, _, responses = local_broker
    search = instruments_pb2.FindInstrumentResponse()
    short = search.instruments.add(uid="uid", ticker="SBER", class_code="TQBR",
                                   lot=10, name="Synthetic", api_trade_available_flag=True)
    assert "currency" not in short.DESCRIPTOR.fields_by_name
    assert "min_price_increment" not in short.DESCRIPTOR.fields_by_name
    full = instruments_pb2.InstrumentResponse()
    full.instrument.uid = "uid"
    full.instrument.ticker = "SBER"
    full.instrument.class_code = "TQBR"
    full.instrument.currency = "rub"
    full.instrument.lot = 10
    full.instrument.min_price_increment.nano = 10_000_000
    responses.update(FindInstrument=search, GetInstrumentBy=full)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    result = client.resolve_instrument("sber")
    assert result.uid == "uid"
    assert result.currency == "rub"
    assert result.min_price_increment == Decimal("0.01")
    assert [name for name, *_ in calls] == ["FindInstrument", "GetInstrumentBy"]
    assert len(channels) == 1

    search.instruments.add(uid="other", ticker="SBER", class_code="SPBXM", lot=1)
    calls.clear()
    with pytest.raises(InstrumentResolutionError, match="ambiguous") as error:
        client.resolve_instrument("sber")
    assert [name for name, *_ in calls] == ["FindInstrument"]
    assert all(isinstance(item, InstrumentCandidate) for item in error.value.candidates)
    assert [item.uid for item in error.value.candidates] == ["other", "uid"]
