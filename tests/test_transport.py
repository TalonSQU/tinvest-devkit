"""Pinned SDK integration against a loopback-only synthetic gRPC server."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event

import grpc
import pytest
import sentry_sdk
from t_tech.invest import CandleInterval, GetOperationsByCursorRequest, InstrumentIdType
from t_tech.invest.exceptions import RequestError
from t_tech.invest.grpc import (
    instruments_pb2, marketdata_pb2, operations_pb2, orders_pb2, stoporders_pb2, users_pb2,
)

from tinvest_devkit import _transport
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import Settings


@pytest.fixture
def local_broker(monkeypatch, request):
    calls = []
    channels = []
    behavior = []
    responses = {}
    release = Event()

    def forbid(*args, **kwargs):
        pytest.fail("unexpected SDK telemetry initialization or capture")

    if getattr(request, "param", True):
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
                elif isinstance(action, tuple):
                    code, detail, tracking = action
                    context.set_trailing_metadata((("x-tracking-id", tracking),))
                    context.abort(code, detail)
                else:
                    context.abort(action, "synthetic RPC failure")
            return responses.get(name, response_cls())
        return respond

    services = (
        (users_pb2, "UsersService", ("GetAccounts",)),
        (instruments_pb2, "InstrumentsService", ("GetInstrumentBy", "FindInstrument", "GetAssets", "GetAssetBy", "OptionsBy",
                                                   "TradingSchedules", "GetFuturesMargin", "BondBy", "CurrencyBy",
                                                   "GetBondCoupons", "GetDividends", "GetBondEvents",
                                                   "ShareBy", "EtfBy", "FutureBy", "OptionBy", "StructuredNoteBy",
                                                   "DfaBy", "Dfas", "Indicatives")),
        (marketdata_pb2, "MarketDataService", ("GetLastPrices", "GetCandles", "GetOrderBook", "GetTradingStatus",
                                               "GetLastTrades", "GetClosePrices")),
        (operations_pb2, "OperationsService", ("GetOperationsByCursor",
                                               "GetPositions", "GetPortfolio", "GetWithdrawLimits", "GetBrokerReport")),
        (orders_pb2, "OrdersService", ("GetOrders", "GetOrderState")),
        (stoporders_pb2, "StopOrdersService", ("GetStopOrders",)),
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


def _capture_forwarded_timeouts(monkeypatch):
    forwarded = []
    original = _transport._DeadlineInterceptor.intercept_unary_unary

    def observe(self, continuation, details, request):
        def record(call_details, value):
            forwarded.append(call_details.timeout)
            return continuation(call_details, value)
        return original(self, record, details, request)

    monkeypatch.setattr(_transport._DeadlineInterceptor, "intercept_unary_unary", observe)
    return forwarded


def test_pinned_sdk_unary_contract_without_error_hub(local_broker, monkeypatch):
    forwarded = _capture_forwarded_timeouts(monkeypatch)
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
    assert forwarded == [5.0] * 8
    # Server time_remaining is a decoded wire timeout, not the exact
    # client-side argument. gRPC Core rounds timeout encoding upward.
    remaining = [deadline for _, _, _, deadline in calls]
    assert all(0 < value <= 6.1 for value in remaining), remaining
    assert calls[1][1].id == "uid"
    assert calls[2][1].query == "SBER"
    assert list(calls[3][1].instrument_id) == ["uid"]
    assert calls[4][1].instrument_id == "uid"
    assert all(request.account_id == "synthetic-account"
               for _, request, _, _ in calls[5:])
    # A closed underlying channel cannot make another RPC.
    with pytest.raises(ValueError):
        channels[0].unary_unary("/unused")(b"", timeout=0.1)


def test_default_client_retries_unavailable_only(local_broker, monkeypatch):
    forwarded = _capture_forwarded_timeouts(monkeypatch)
    calls, _, behavior, _, _ = local_broker
    behavior.extend([grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.UNAVAILABLE])
    delays = []
    client = TInvestReadClient(Settings(token="synthetic", account_id=None),
                              sleep_func=delays.append)
    assert client.get_accounts() == []
    assert len(calls) == 3
    assert delays == [0.5, 1.0]
    assert forwarded == [10.0, 10.0, 10.0]
    remaining = [deadline for _, _, _, deadline in calls]
    assert all(0 < value <= 11.1 for value in remaining), remaining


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
    full.instrument.exchange = "TEST"
    full.instrument.asset_uid = "asset"
    full.instrument.lot = 10
    full.instrument.min_price_increment.nano = 10_000_000
    responses.update(FindInstrument=search, GetInstrumentBy=full)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    result = client.resolve_instrument("sber")
    assert result.uid == "uid"
    assert result.currency == "rub"
    assert result.exchange == "TEST" and result.asset_uid == "asset"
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


def test_generated_services_map_populated_financial_responses(local_broker):
    from decimal import Decimal
    from t_tech.invest import OperationState

    calls, channels, _, _, responses = local_broker
    account_id = "synthetic-account"
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)

    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id=account_id, name="Synthetic", type=1, status=2)
    positions = operations_pb2.PositionsResponse(account_id=account_id)
    positions.money.add(currency="rub", units=100, nano=500_000_000)
    positions.securities.add(instrument_uid="uid", ticker="SBER", balance=7, blocked=2)
    portfolio = operations_pb2.PortfolioResponse(account_id=account_id)
    portfolio.total_amount_portfolio.currency = "rub"
    portfolio.total_amount_portfolio.units = 123
    portfolio.total_amount_portfolio.nano = 125_000_000
    item = portfolio.positions.add(instrument_uid="uid", ticker="SBER")
    item.quantity.units = 7
    item.current_price.currency = "rub"
    item.current_price.units = 10
    item.current_price.nano = 250_000_000
    history = operations_pb2.GetOperationsByCursorResponse()
    op = history.items.add(id="operation", broker_account_id=account_id,
                           instrument_uid="uid", state=1, quantity=2, quantity_done=2)
    op.date.FromDatetime(now)
    op.payment.currency = "rub"
    op.payment.units = -20
    op.payment.nano = -500_000_000
    op.commission.currency = "rub"
    op.commission.nano = -25_000_000
    trade = op.trades_info.trades.add(num="trade", quantity=2)
    trade.date.FromDatetime(now)
    trade.price.currency = "rub"
    trade.price.units = 10
    trade.price.nano = 250_000_000
    prices = marketdata_pb2.GetLastPricesResponse()
    price = prices.last_prices.add(instrument_uid="uid")
    price.price.units = 10
    price.price.nano = 250_000_000
    price.time.FromDatetime(now)
    candles = marketdata_pb2.GetCandlesResponse()
    candle = candles.candles.add(volume=15, is_complete=True, candle_source=1)
    candle.close.units = 10
    candle.close.nano = 125_000_000
    candle.time.FromDatetime(now)
    responses.update(GetAccounts=accounts, GetPositions=positions,
                     GetPortfolio=portfolio, GetOperationsByCursor=history,
                     GetLastPrices=prices, GetCandles=candles)

    client = TInvestReadClient(Settings(token="synthetic", account_id=account_id))
    scope = client.for_account(account_id)
    assert scope.account.account_type == 1
    assert scope.account.status == 2
    snapshot = scope.get_positions()
    assert snapshot.money[0].amount == Decimal("100.5")
    assert snapshot.securities[0].balance == Decimal(7)
    assert snapshot.securities[0].blocked == Decimal(2)
    pf = scope.get_portfolio()
    assert pf.total_amount_portfolio == Decimal("123.125")
    assert pf.positions[0].quantity == Decimal(7)
    assert pf.positions[0].current_price == Decimal("10.25")
    operation = scope.get_all_operations()[0]
    assert operation.payment == Decimal("-20.5")
    assert operation.commission == Decimal("-0.025")
    assert operation.trades[0].price == Decimal("10.25")
    assert client.get_last_prices(["uid"])[0].price == Decimal("10.25")
    bar = client.get_historical_candles(
        "uid", from_=datetime(2026, 1, 1, tzinfo=timezone.utc), to=now,
        interval=CandleInterval.CANDLE_INTERVAL_DAY, limit=1,
    )[0]
    assert bar.close == Decimal("10.125")
    assert bar.timestamp == now
    assert bar.volume == 15 and bar.is_complete
    requests = {name: request for name, request, *_ in calls}
    cursor = requests["GetOperationsByCursor"]
    assert cursor.account_id == account_id and cursor.limit == 1000
    assert cursor.state == int(OperationState.OPERATION_STATE_EXECUTED)
    assert not cursor.without_trades and not cursor.without_commissions
    assert requests["GetCandles"].limit == 1
    assert requests["GetCandles"].interval == int(CandleInterval.CANDLE_INTERVAL_DAY)
    assert requests["GetCandles"].instrument_id == "uid"
    assert not requests["GetCandles"].figi
    assert len(channels) == len(calls) == 6


def test_generated_transport_exposes_only_read_adapters(local_broker):
    with _transport.open_read_services("synthetic") as services:
        assert not hasattr(services, "orders")
        for name in ("post_order", "post_order_async", "cancel_order", "replace_order",
                     "post_stop_order", "cancel_stop_order"):
            assert not hasattr(services.order_reads, name)
        assert not hasattr(services, "sandbox")
        assert not hasattr(services, "market_data_stream")
        assert callable(services.operations.get_withdraw_limits)
        # The newly reviewed read does not grant any money movement capability.
        for name in ("withdraw", "withdraw_money", "transfer_money"):
            assert not hasattr(services.operations, name)
        assert not hasattr(services.instruments, "get_favorites")


def test_read_session_reuses_channel_and_preserves_parent(local_broker):
    calls, channels, _, _, responses = local_broker
    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id="synthetic-account", name="Synthetic", type=1, status=2)
    responses["GetAccounts"] = accounts
    responses["GetPositions"] = operations_pb2.PositionsResponse(account_id="synthetic-account")
    responses["GetPortfolio"] = operations_pb2.PortfolioResponse(account_id="synthetic-account")
    parent = TInvestReadClient(Settings(token="synthetic", account_id="synthetic-account"))
    with parent.session() as child:
        scope = child.for_account("synthetic-account")
        assert scope.get_positions().account_id == "synthetic-account"
        assert scope.get_portfolio().account_id == "synthetic-account"
        assert child.get_accounts()[0].account_id == "synthetic-account"
        assert len(channels) == 1
        assert child is not parent
    assert len(calls) == 4
    with pytest.raises(ValueError):
        channels[0].unary_unary("/unused")(b"", timeout=0.1)
    with pytest.raises(RuntimeError, match="closed"):
        child.get_accounts()
    with pytest.raises(RuntimeError, match="closed"):
        scope.get_positions()
    assert len(calls) == 4
    assert parent.get_accounts()[0].account_id == "synthetic-account"
    assert len(channels) == 2


def test_read_session_keeps_retry_and_deadline_policy(local_broker, monkeypatch):
    calls, channels, behavior, _, _ = local_broker
    forwarded = _capture_forwarded_timeouts(monkeypatch)
    behavior.extend([grpc.StatusCode.UNAVAILABLE])
    delays = []
    parent = TInvestReadClient(Settings(token="synthetic"), rpc_timeout_seconds=3.0,
                               retry_attempts=2, retry_delay_seconds=0.125, sleep_func=delays.append)
    with parent.session() as child:
        assert child.get_accounts() == []
        assert child.get_accounts() == []
    assert len(channels) == 1
    assert len(calls) == 3
    assert forwarded == [3.0] * 3
    assert delays == [0.125]


def test_read_session_closes_on_exception(local_broker):
    _, channels, _, _, _ = local_broker
    parent = TInvestReadClient(Settings(token="synthetic"))
    with pytest.raises(LookupError, match="body failed"):
        with parent.session() as child:
            child.get_accounts()
            raise LookupError("body failed")
    assert len(channels) == 1
    with pytest.raises(ValueError):
        channels[0].unary_unary("/unused")(b"", timeout=0.1)
    with pytest.raises(RuntimeError, match="closed"):
        child.get_accounts()


def test_read_session_rejects_other_threads_and_nesting(local_broker):
    calls, channels, _, _, _ = local_broker
    parent = TInvestReadClient(Settings(token="synthetic"))
    with parent.session() as child:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with pytest.raises(RuntimeError, match="another thread"):
                pool.submit(child.get_accounts).result(timeout=5)
        with pytest.raises(RuntimeError, match="nested"):
            with child.session():
                pytest.fail("nested session entered")
        assert calls == []
        assert child.get_accounts() == []
    assert len(channels) == 1
    assert len(calls) == 1


def test_read_session_rejects_token_changes_and_reentrant_borrow(local_broker):
    calls, _, _, _, _ = local_broker
    parent = TInvestReadClient(Settings(token="synthetic"))
    with parent.session() as child:
        child.settings = Settings(token="different-synthetic")
        with pytest.raises(RuntimeError, match="token cannot change"):
            child.get_accounts()
        child.settings = parent.settings
        with child.client_factory(parent.settings.token):
            with pytest.raises(RuntimeError, match="already executing"):
                child.get_accounts()
        assert calls == []
        assert child.get_accounts() == []


def test_read_session_custom_factory_has_one_enter_and_exit():
    from contextlib import contextmanager
    from types import SimpleNamespace
    events = []
    @contextmanager
    def factory(token):
        events.append(("enter", token))
        try:
            yield SimpleNamespace(users=SimpleNamespace(
                get_accounts=lambda: SimpleNamespace(accounts=[])))
        finally:
            events.append(("exit", token))
    parent = TInvestReadClient(Settings(token="synthetic"), client_factory=factory)
    with parent.session() as child:
        assert child.get_accounts() == []
        assert child.get_accounts() == []
    assert events == [("enter", "synthetic"), ("exit", "synthetic")]
    with pytest.raises(RuntimeError, match="closed"):
        child.get_accounts()
    assert parent.get_accounts() == []
    assert len(events) == 4


@pytest.mark.parametrize("local_broker", [False], indirect=True)
def test_real_sdk_logging_does_not_emit_synthetic_secret(local_broker, caplog):
    """Actual error decorator; no monkeypatch of Sentry or SDK logging."""
    import logging

    calls, channels, behavior, _, _ = local_broker
    marker = "synthetic-private-marker-tdk"
    tracking = "synthetic-tracking-tdk"
    logger = logging.getLogger("t_tech.invest.logging")
    initial_filters = tuple(logger.filters)
    behavior.append((grpc.StatusCode.PERMISSION_DENIED, marker, tracking))
    client = TInvestReadClient(Settings(token="synthetic-only"), retry_attempts=1)
    with caplog.at_level(logging.INFO, logger=logger.name):
        with client.session() as child:
            with pytest.raises(RequestError) as error:
                child.get_accounts()
            assert error.value.code == grpc.StatusCode.PERMISSION_DENIED
            assert child.get_accounts() == []
    assert len(calls) == 2 and len(channels) == 1
    records = [r for r in caplog.records if r.name == logger.name]
    assert any(r.getMessage() == "T-Invest SDK request failed" for r in records)
    assert any(r.getMessage() == "T-Invest SDK request event" for r in records)
    assert all(marker not in r.getMessage() and tracking not in r.getMessage() for r in records)
    assert tuple(logger.filters) == initial_filters


def test_market_depth_and_trading_status_on_pinned_sdk(local_broker):
    from decimal import Decimal
    from tinvest_devkit.models import OrderBookLevel

    calls, channels, _, _, responses = local_broker
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    book = marketdata_pb2.GetOrderBookResponse(instrument_uid="uid", depth=2,
                                              ticker="SYN", class_code="TEST")
    bid = book.bids.add(quantity=7)
    bid.price.units, bid.price.nano = 10, 123_456_789
    ask = book.asks.add(quantity=3)
    ask.price.units, ask.price.nano = 10, 234_567_891
    book.last_price.units = 10
    book.close_price.units = 9
    book.limit_up.units = 12
    book.limit_down.units = 8
    for timestamp in (book.orderbook_ts, book.last_price_ts, book.close_price_ts):
        timestamp.FromDatetime(now)
    status = marketdata_pb2.GetTradingStatusResponse(
        instrument_uid="uid", ticker="SYN", class_code="TEST", trading_status=5,
        limit_order_available_flag=True, market_order_available_flag=False,
        api_trade_available_flag=True, bestprice_order_available_flag=True,
        only_best_price=False)
    responses.update(GetOrderBook=book, GetTradingStatus=status)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as session:
        result = session.get_order_book("uid", depth=2)
        flags = session.get_trading_status("uid")
    assert result.bids == (OrderBookLevel(Decimal("10.123456789"), 7),)
    assert result.asks == (OrderBookLevel(Decimal("10.234567891"), 3),)
    assert result.depth == 2 and result.timestamp == now
    assert result.last_price_timestamp == now and result.close_price_timestamp == now
    assert (result.last_price, result.close_price, result.limit_up, result.limit_down) == (
        Decimal("10"), Decimal("9"), Decimal("12"), Decimal("8"))
    assert flags.trading_status == 5 and flags.limit_order_available and flags.api_trade_available
    assert flags.bestprice_order_available and not flags.market_order_available and not flags.only_best_price
    assert [row[0] for row in calls] == ["GetOrderBook", "GetTradingStatus"]
    assert calls[0][1].instrument_id == calls[1][1].instrument_id == "uid"
    assert calls[0][1].depth == 2
    assert len(channels) == 1
    with pytest.raises(ValueError):
        channels[0].unary_unary("/unused")(b"", timeout=0.1)


@pytest.mark.parametrize("depth", [0, -1, 51, True, 2.5, "20"])
def test_market_depth_rejected_before_rpc(depth):
    def forbidden(*args):
        pytest.fail("invalid depth reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError, match="depth"):
        client.get_order_book("uid", depth=depth)


@pytest.mark.parametrize("uid", ["", " ", "uid ", None, 123])
def test_market_uid_rejected_before_rpc(uid):
    def forbidden(*args):
        pytest.fail("invalid UID reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    for method in (client.get_order_book, client.get_trading_status):
        with pytest.raises(ValueError, match="instrument_uid"):
            method(uid)


def test_market_response_identity_and_depth(local_broker):
    from tinvest_devkit.client import InstrumentResolutionError

    calls, _, _, _, responses = local_broker
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    responses["GetOrderBook"] = marketdata_pb2.GetOrderBookResponse(instrument_uid="other", depth=1)
    responses["GetTradingStatus"] = marketdata_pb2.GetTradingStatusResponse(instrument_uid="other")
    with pytest.raises(InstrumentResolutionError, match="different instrument"):
        client.get_order_book("uid")
    with pytest.raises(InstrumentResolutionError, match="different instrument"):
        client.get_trading_status("uid")
    book = marketdata_pb2.GetOrderBookResponse(instrument_uid="uid", depth=3)
    responses["GetOrderBook"] = book
    with pytest.raises(ValueError, match="depth"):
        client.get_order_book("uid", depth=2)
    book.depth = 1
    book.bids.add(quantity=1)
    book.bids.add(quantity=1)
    with pytest.raises(ValueError, match="depth"):
        client.get_order_book("uid", depth=2)
    del book.bids[:]
    result = client.get_order_book("uid", depth=2)
    assert result.bids == result.asks == ()
    assert result.depth == 1


def test_market_read_retry_policy(local_broker):
    calls, _, behavior, _, responses = local_broker
    responses["GetTradingStatus"] = marketdata_pb2.GetTradingStatusResponse(instrument_uid="uid")
    delays = []
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), sleep_func=delays.append)
    behavior.append(grpc.StatusCode.UNAVAILABLE)
    assert client.get_trading_status("uid").instrument_uid == "uid"
    assert delays == [0.5]
    behavior.append(grpc.StatusCode.PERMISSION_DENIED)
    with pytest.raises(RequestError) as error:
        client.get_order_book("uid")
    assert error.value.code == grpc.StatusCode.PERMISSION_DENIED
    assert [row[0] for row in calls] == ["GetTradingStatus", "GetTradingStatus", "GetOrderBook"]


def test_asset_catalog_pinned_contract(local_broker):
    from tinvest_devkit.catalog import CatalogKind, CatalogScope, InstrumentLink

    calls, channels, _, _, responses = local_broker
    catalog = instruments_pb2.AssetsResponse()
    asset = catalog.assets.add(uid="asset", name="Synthetic", type=4)
    item = asset.instruments.add(uid="uid", position_uid="position", ticker="SYN",
                                 class_code="TEST", instrument_type="share", instrument_kind=2)
    item.links.add(type="underlying", instrument_uid="external")
    asset.instruments.add(uid="other", ticker="OTHER", instrument_kind=11)
    catalog.assets.add(uid="second", name="Second", type=3).instruments.add(uid="uid")
    responses["GetAssets"] = catalog
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as child:
        result = child.get_asset_catalog(scope=CatalogScope.ALL)
        assert result.scope is CatalogScope.ALL and result.kind is None
        assert [x.uid for x in result.assets] == ["asset", "second"]
        assert result.assets[0].asset_type == 4
        assert result.assets[0].instruments[0].position_uid == "position"
        assert result.assets[0].instruments[0].links == (InstrumentLink("underlying", "external"),)
        assert result.assets[0].instruments[1].instrument_kind == 11
        assert result.assets[0].instruments[1].figi is None
        for kind in CatalogKind:
            assert child.get_asset_catalog(kind=kind).kind is kind
    assert len(channels) == 1
    assert all(row[0] == "GetAssets" for row in calls)
    assert calls[0][1].instrument_status == 2
    assert not calls[0][1].HasField("instrument_type")
    assert [row[1].instrument_type for row in calls[1:]] == list(range(1, 12))
    assert all(row[1].instrument_status == 1 for row in calls[1:])


def test_asset_catalog_rejects_malformed_identity(local_broker):
    calls, _, _, _, responses = local_broker
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    response = instruments_pb2.AssetsResponse()
    asset = response.assets.add(uid="asset")
    asset.instruments.add(uid="uid")
    asset.instruments.add(uid="uid")
    responses["GetAssets"] = response
    with pytest.raises(ValueError, match="duplicate instrument"):
        client.get_asset_catalog()
    del asset.instruments[:]
    response.assets.add(uid="asset")
    with pytest.raises(ValueError, match="duplicate asset"):
        client.get_asset_catalog()
    del response.assets[:]
    response.assets.add(uid="")
    with pytest.raises(ValueError, match="asset_uid"):
        client.get_asset_catalog()
    del response.assets[:]
    assert client.get_asset_catalog().assets == ()


def test_option_chain_pinned_contract(local_broker):
    from decimal import Decimal

    calls, _, _, _, responses = local_broker
    response = instruments_pb2.OptionsResponse()
    option = response.instruments.add(uid="option", ticker="SYN-C", class_code="OPT",
        position_uid="option-position", basic_asset_position_uid="underlying-position",
        basic_asset="SYN", lot=10, currency="rub", settlement_currency="rub",
        direction=2, payment_type=1, style=2, settlement_type=1,
        trading_status=5, api_trade_available_flag=True, buy_available_flag=True,
        for_qual_investor_flag=True)
    option.strike_price.currency = "rub"
    option.strike_price.units, option.strike_price.nano = 100, 123456789
    option.basic_asset_size.units = 10
    option.min_price_increment.nano = 10_000_000
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    option.expiration_date.FromDatetime(now)
    responses["OptionsBy"] = response
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    result = client.get_option_chain("asset", expected_position_uid="underlying-position")
    assert result.requested_asset_uid == "asset"
    row = result.options[0]
    assert row.strike_price == Decimal("100.123456789") and row.strike_currency == "rub"
    assert row.min_price_increment == Decimal("0.01") and row.basic_asset_size == Decimal(10)
    assert row.direction == 2 and row.expiration == now
    assert row.api_trade_available and row.buy_available and not row.sell_available
    assert row.for_qual_investor and row.lot == 10
    assert calls[0][0] == "OptionsBy" and calls[0][1].basic_asset_uid == "asset"
    assert not calls[0][1].HasField("basic_asset_position_uid")
    with pytest.raises(ValueError, match="underlying position"):
        client.get_option_chain("asset", expected_position_uid="wrong")
    response.instruments.add().CopyFrom(option)
    with pytest.raises(ValueError, match="duplicate option"):
        client.get_option_chain("asset")


@pytest.mark.parametrize("kwargs", [{"scope": 1}, {"scope": True}, {"kind": 2}, {"kind": "share"}])
def test_catalog_bad_filters_do_not_open_transport(kwargs):
    def forbidden(*args):
        pytest.fail("invalid filters reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError):
        client.get_asset_catalog(**kwargs)


@pytest.mark.parametrize("asset,position", [("", None), (" ", None), (None, None), ("asset", "")])
def test_option_bad_identity_does_not_open_transport(asset, position):
    def forbidden(*args):
        pytest.fail("invalid identity reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError):
        client.get_option_chain(asset, expected_position_uid=position)


def test_read_only_order_audit_pinned_contract(local_broker):
    from decimal import Decimal
    from tinvest_devkit.order_reads import OrderIdKind, OrderPriceKind

    calls, channels, _, _, responses = local_broker
    account_id = "synthetic-account"
    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id=account_id, name="Synthetic", type=1, status=2)
    orders = orders_pb2.GetOrdersResponse()
    order = orders.orders.add(order_id="exchange", order_request_id="request",
                             instrument_uid="uid", lots_requested=5, lots_executed=2,
                             execution_report_status=5, direction=1, order_type=1,
                             currency="rub", ticker="SYN", class_code="TQBR")
    order.executed_commission.currency = "rub"
    order.executed_commission.nano = 125_000_000
    fill = order.stages.add(trade_id="fill", quantity=2)
    fill.price.currency = "rub"
    fill.price.units = 100
    fill.price.nano = 500_000_000
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    fill.execution_time.FromDatetime(now)
    stops = stoporders_pb2.GetStopOrdersResponse()
    stop = stops.stop_orders.add(stop_order_id="stop", instrument_uid="uid",
                                 lots_requested=1, status=2, direction=2, order_type=2)
    stop.stop_price.currency = "rub"
    stop.stop_price.units = 95
    stop.trailing_data.indent.nano = 250_000_000
    responses.update(GetAccounts=accounts, GetOrders=orders, GetOrderState=order,
                     GetStopOrders=stops)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as child:
        scope = child.for_account(account_id)
        row, = scope.get_active_orders()
        assert row.requested_account_id == account_id
        assert (row.exchange_order_id, row.request_id) == ("exchange", "request")
        assert (row.lots_requested, row.lots_executed, row.status) == (5, 2, 5)
        assert row.executed_commission.value == Decimal("0.125")
        assert row.fills[0].price.value == Decimal("100.5")
        assert row.fills[0].quantity_lots == 2 and row.fills[0].execution_time == now
        from dataclasses import replace
        assert row.requested_price_kind is None
        assert scope.get_order_state("exchange") == replace(
            row, requested_price_kind=OrderPriceKind.CURRENCY)
        assert scope.get_order_state("request", id_kind=OrderIdKind.REQUEST,
                                     price_kind=OrderPriceKind.POINT) == replace(
            row, requested_price_kind=OrderPriceKind.POINT)
        s, = scope.get_active_stop_orders()
        assert s.stop_order_id == "stop" and s.exchange_order_id is None
        assert s.stop_price.value == Decimal("95") and s.stop_price.currency == "rub"
        assert s.trailing_data.indent == Decimal("0.25")
        assert len(channels) == 1
    assert [name for name, *_ in calls] == [
        "GetAccounts", "GetOrders", "GetOrderState", "GetOrderState", "GetStopOrders"]
    assert all(req.account_id == account_id for _, req, *_ in calls[1:])
    assert not calls[1][1].HasField("advanced_filters")
    assert (calls[2][1].order_id_type, calls[2][1].price_type) == (1, 2)
    assert (calls[3][1].order_id_type, calls[3][1].price_type) == (2, 1)
    assert calls[4][1].status == 2
    assert not calls[4][1].HasField("from") and not calls[4][1].HasField("to")
    with pytest.raises(RuntimeError, match="closed"):
        scope.get_active_orders()


def test_order_audit_rejects_mismatches_and_duplicates(local_broker):
    from tinvest_devkit.order_reads import OrderIdKind

    calls, _, _, _, responses = local_broker
    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id="account", name="Synthetic", type=1, status=2)
    responses["GetAccounts"] = accounts
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    scope = client.for_account("account")
    responses["GetOrderState"] = orders_pb2.OrderState(order_id="other", order_request_id="r")
    with pytest.raises(ValueError, match="different order"):
        scope.get_order_state("expected")
    with pytest.raises(ValueError, match="different order"):
        scope.get_order_state("expected", id_kind=OrderIdKind.REQUEST)
    bad = orders_pb2.GetOrdersResponse()
    bad.orders.add(order_id="x", lots_requested=1, lots_executed=2)
    responses["GetOrders"] = bad
    with pytest.raises(ValueError, match="lot counts"):
        scope.get_active_orders()
    bad.orders[0].lots_executed = 0
    bad.orders.add(order_id="x")
    with pytest.raises(ValueError, match="Duplicate"):
        scope.get_active_orders()
    stops = stoporders_pb2.GetStopOrdersResponse()
    stops.stop_orders.add(stop_order_id="s")
    stops.stop_orders.add(stop_order_id="s")
    responses["GetStopOrders"] = stops
    with pytest.raises(ValueError, match="duplicate"):
        scope.get_active_stop_orders()
    count = len(calls)
    with pytest.raises(ValueError):
        scope.get_order_state("id", id_kind=1)
    with pytest.raises(ValueError):
        scope.get_order_state("id", price_kind=2)
    with pytest.raises(ValueError):
        scope.get_order_state("")
    assert len(calls) == count


def test_trade_tape_pinned_contract(local_broker):
    from datetime import timedelta
    from decimal import Decimal
    from tinvest_devkit.market_history import TradeSource

    calls, channels, _, _, responses = local_broker
    start = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)
    end = start + timedelta(hours=1)
    zone = timezone(timedelta(hours=3))
    response = marketdata_pb2.GetLastTradesResponse()
    trade = response.trades.add(instrument_uid="uid", ticker="SYN", class_code="TEST",
                                quantity=7, direction=1, trade_source=1)
    trade.price.units, trade.price.nano = 10, 123456789
    trade.time.FromDatetime(start + timedelta(seconds=1))
    response.trades.add().CopyFrom(trade)
    responses["GetLastTrades"] = response
    parent = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with parent.session() as child:
        tape = child.get_last_trades("uid", from_=start.astimezone(zone),
                                     to=end.astimezone(zone), source=TradeSource.EXCHANGE)
        assert tape.from_ == start and tape.to == end and tape.source is TradeSource.EXCHANGE
        assert tape.trades[0] == tape.trades[1] and len(tape.trades) == 2
        assert tape.trades[0].price == Decimal("10.123456789")
        assert tape.trades[0].quantity_lots == 7 and tape.trades[0].direction == 1
        assert tape.trades[0].source == 1
        del response.trades[:]
        assert child.get_last_trades("uid", from_=start, to=end).trades == ()
    assert len(channels) == 1
    assert [row[0] for row in calls] == ["GetLastTrades", "GetLastTrades"]
    assert calls[0][1].instrument_id == "uid" and not calls[0][1].HasField("figi")
    assert calls[0][1].trade_source == 1 and calls[1][1].trade_source == 3
    assert getattr(calls[0][1], "from").ToDatetime(tzinfo=timezone.utc) == start
    assert calls[0][1].to.ToDatetime(tzinfo=timezone.utc) == end


def test_trade_tape_rejects_bad_response(local_broker):
    from datetime import timedelta

    _, _, _, _, responses = local_broker
    start = datetime(2026, 1, 2, tzinfo=timezone.utc)
    end = start + timedelta(hours=1)
    response = marketdata_pb2.GetLastTradesResponse()
    trade = response.trades.add(instrument_uid="other", quantity=1)
    trade.time.FromDatetime(start)
    responses["GetLastTrades"] = response
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with pytest.raises(ValueError, match="different instrument"):
        client.get_last_trades("uid", from_=start, to=end)
    trade.instrument_uid = "uid"
    trade.quantity = 0
    with pytest.raises(ValueError, match="lot count"):
        client.get_last_trades("uid", from_=start, to=end)
    trade.quantity = 1
    trade.time.FromDatetime(end + timedelta(seconds=1))
    with pytest.raises(ValueError, match="timestamp"):
        client.get_last_trades("uid", from_=start, to=end)


@pytest.mark.parametrize("case", ["naive", "reverse", "equal", "long", "source", "uid"])
def test_bad_trade_window_before_rpc(case):
    from datetime import timedelta
    from tinvest_devkit.market_history import TradeSource

    def forbidden(*args):
        pytest.fail("invalid trade window reached transport")
    start = datetime(2026, 1, 2, tzinfo=timezone.utc)
    end = start + timedelta(hours=1)
    uid, source = "uid", TradeSource.ALL
    if case == "naive":
        start = start.replace(tzinfo=None)
    elif case == "reverse":
        start, end = end, start
    elif case == "equal":
        end = start
    elif case == "long":
        end += timedelta(microseconds=1)
    elif case == "source":
        source = 3
    else:
        uid = " "
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError):
        client.get_last_trades(uid, from_=start, to=end, source=source)


def test_close_price_batch_pinned_contract(local_broker):
    from decimal import Decimal

    calls, _, _, _, responses = local_broker
    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    response = marketdata_pb2.GetClosePricesResponse()
    item = response.close_prices.add(instrument_uid="b", ticker="SYN")
    item.price.units, item.price.nano = 20, 125000000
    item.evening_session_price.units = 21
    item.time.FromDatetime(now)
    item.evening_session_price_time.FromDatetime(now)
    responses["GetClosePrices"] = response
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    result = client.get_close_prices(["a", "b", "c"])
    assert result.requested_uids == ("a", "b", "c")
    assert result.missing_uids == ("a", "c")
    row, = result.prices
    assert row.instrument_uid == "b" and row.price == Decimal("20.125")
    assert row.evening_session_price == Decimal("21") and row.timestamp == now
    assert row.evening_session_timestamp == now
    assert [item.instrument_id for item in calls[0][1].instruments] == ["a", "b", "c"]
    response.close_prices.add().CopyFrom(item)
    with pytest.raises(ValueError, match="duplicate"):
        client.get_close_prices(["b"])
    del response.close_prices[1:]
    with pytest.raises(ValueError, match="unexpected"):
        client.get_close_prices(["a"])
    del response.close_prices[:]
    assert client.get_close_prices(["b"]).missing_uids == ("b",)


@pytest.mark.parametrize("uids", ["uid", ["a", "a"], [" "], [None],
                                  [str(i) for i in range(101)]])
def test_bad_close_price_batch_before_rpc(uids):
    def forbidden(*args):
        pytest.fail("invalid close price batch reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError):
        client.get_close_prices(uids)


def test_empty_close_price_batch_never_fetches_market():
    def forbidden(*args):
        pytest.fail("empty batch reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    result = client.get_close_prices([])
    assert result.requested_uids == result.prices == result.missing_uids == ()


def test_trading_schedule_pinned_contract(local_broker):
    from datetime import timedelta

    calls, channels, _, _, responses = local_broker
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    end = start + timedelta(days=2)
    response = instruments_pb2.TradingSchedulesResponse()
    exchange = response.exchanges.add(exchange="TEST")
    day = exchange.days.add(is_trading_day=True)
    day.date.FromDatetime(start)
    day.start_time.FromDatetime(start + timedelta(hours=7))
    day.end_time.FromDatetime(start + timedelta(hours=16))
    interval = day.intervals.add(type="broker-session")
    interval.interval.start_ts.FromDatetime(start + timedelta(hours=7))
    interval.interval.end_ts.FromDatetime(start + timedelta(hours=10))
    holiday = exchange.days.add(is_trading_day=False)
    holiday.date.FromDatetime(start + timedelta(days=1))
    responses["TradingSchedules"] = response
    parent = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with parent.session() as child:
        result = child.get_trading_schedule("TEST", from_=start, to=end)
        assert result.exchange_returned and result.requested_exchange == "TEST"
        assert result.from_ == start and result.to == end
        a, b = result.days
        assert a.is_trading_day and not b.is_trading_day
        assert a.start_time == start + timedelta(hours=7)
        assert a.end_time == start + timedelta(hours=16)
        assert a.opening_auction_start_time is None and b.start_time is None
        assert a.intervals[0].interval_type == "broker-session"
        assert a.intervals[0].end == start + timedelta(hours=10)
        assert b.intervals == ()
        del response.exchanges[:]
        missing = child.get_trading_schedule("TEST", from_=start, to=end)
        assert not missing.exchange_returned and missing.days == ()
    assert len(channels) == 1
    assert [row[0] for row in calls] == ["TradingSchedules", "TradingSchedules"]
    request = calls[0][1]
    assert request.exchange == "TEST"
    assert getattr(request, "from").ToDatetime(tzinfo=timezone.utc) == start
    assert request.to.ToDatetime(tzinfo=timezone.utc) == end


def test_schedule_rejects_bad_response(local_broker):
    from datetime import timedelta

    _, _, _, _, responses = local_broker
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    response = instruments_pb2.TradingSchedulesResponse()
    exchange = response.exchanges.add(exchange="other")
    responses["TradingSchedules"] = response
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with pytest.raises(ValueError, match="exchange"):
        client.get_trading_schedule("TEST", from_=start, to=end)
    exchange.exchange = "TEST"
    day = exchange.days.add()
    with pytest.raises(ValueError, match="date"):
        client.get_trading_schedule("TEST", from_=start, to=end)
    day.date.FromDatetime(start)
    row = day.intervals.add(type="bad")
    row.interval.start_ts.FromDatetime(end)
    row.interval.end_ts.FromDatetime(start)
    with pytest.raises(ValueError, match="interval"):
        client.get_trading_schedule("TEST", from_=start, to=end)
    del day.intervals[:]
    exchange.days.add().CopyFrom(day)
    with pytest.raises(ValueError, match="duplicate trading day"):
        client.get_trading_schedule("TEST", from_=start, to=end)


@pytest.mark.parametrize("case", ["naive", "reverse", "long", "empty-exchange", "uid"])
def test_reference_invalid_inputs_before_rpc(case):
    from datetime import timedelta

    def forbidden(*args):
        pytest.fail("invalid reference input reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    end = start + timedelta(days=7)
    exchange = "TEST"
    if case == "naive":
        start = start.replace(tzinfo=None)
    elif case == "reverse":
        start, end = end, start
    elif case == "long":
        end += timedelta(seconds=1)
    elif case == "empty-exchange":
        exchange = ""
    if case == "uid":
        with pytest.raises(ValueError):
            client.get_futures_margin(" ")
    else:
        with pytest.raises(ValueError):
            client.get_trading_schedule(exchange, from_=start, to=end)


def test_futures_margin_pinned_contract(local_broker):
    from decimal import Decimal

    calls, _, behavior, _, responses = local_broker
    response = instruments_pb2.GetFuturesMarginResponse()
    response.initial_margin_on_buy.currency = "rub"
    response.initial_margin_on_buy.units = 100
    response.initial_margin_on_buy.nano = 125000000
    response.initial_margin_on_sell.currency = "usd"
    response.initial_margin_on_sell.units = 90
    response.min_price_increment.nano = 100000000
    response.min_price_increment_amount.nano = 250000000
    responses["GetFuturesMargin"] = response
    delays = []
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), sleep_func=delays.append)
    behavior.append(grpc.StatusCode.UNAVAILABLE)
    result = client.get_futures_margin("future")
    assert result.requested_instrument_uid == "future"
    assert (result.initial_margin_on_buy, result.buy_currency) == (Decimal("100.125"), "rub")
    assert (result.initial_margin_on_sell, result.sell_currency) == (Decimal("90"), "usd")
    assert result.min_price_increment == Decimal("0.1")
    assert result.min_price_increment_amount == Decimal("0.25")
    assert delays == [0.5]
    assert [row[0] for row in calls] == ["GetFuturesMargin", "GetFuturesMargin"]
    assert all(row[1].instrument_id == "future" and not row[1].figi for row in calls)


def test_specialized_cards_on_pinned_sdk(local_broker):
    from decimal import Decimal

    calls, channels, _, _, responses = local_broker
    bond = instruments_pb2.BondResponse()
    item = bond.instrument
    item.uid, item.ticker, item.class_code, item.currency = "bond", "SYN", "TEST", "rub"
    item.lot = 2
    item.nominal.currency, item.nominal.units = "usd", 1000
    item.initial_nominal.currency, item.initial_nominal.units = "usd", 1200
    item.aci_value.currency, item.aci_value.nano = "rub", 125000000
    item.amortization_flag = item.floating_coupon_flag = True
    item.coupon_quantity_per_year = 4
    item.maturity_date.FromDatetime(datetime(2030, 1, 1, tzinfo=timezone.utc))
    item.asset_uid, item.position_uid = "asset", "position"
    currency = instruments_pb2.CurrencyResponse()
    item = currency.instrument
    item.uid, item.currency, item.iso_currency_name = "currency", "rub", "jpy"
    item.lot = 1000
    item.nominal.units, item.nominal.currency = 100, "jpy"
    responses.update(BondBy=bond, CurrencyBy=currency)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as child:
        b = child.get_bond_card("bond")
        c = child.get_currency_card("currency")
        assert b.reference.asset_uid == "asset" and b.reference.position_uid == "position"
        assert b.reference.settlement_currency == "rub" and b.reference.lot == 2
        assert (b.nominal.value, b.nominal.currency) == (Decimal(1000), "usd")
        assert b.initial_nominal.value == Decimal(1200)
        assert b.aci_value.value == Decimal("0.125") and b.aci_value.currency == "rub"
        assert b.maturity_date == datetime(2030, 1, 1, tzinfo=timezone.utc)
        assert b.call_date is None and b.amortization and b.floating_coupon
        assert b.coupon_quantity_per_year == 4
        assert c.iso_currency_name == "jpy" and c.nominal.value == Decimal(100)
        assert c.reference.lot == 1000
    assert len(channels) == 1
    assert [(row[0], row[1].id_type, row[1].id) for row in calls] == [
        ("BondBy", 3, "bond"), ("CurrencyBy", 3, "currency")]


def test_specialized_cards_reject_mismatch(local_broker):
    _, _, _, _, responses = local_broker
    responses["BondBy"] = instruments_pb2.BondResponse()
    responses["CurrencyBy"] = instruments_pb2.CurrencyResponse()
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    for method in (client.get_bond_card, client.get_currency_card):
        with pytest.raises(ValueError, match="different instrument"):
            method("uid")


def test_specialized_cards_invalid_uid_before_rpc():
    def forbidden(*args):
        pytest.fail("invalid UID reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    for method in (client.get_bond_card, client.get_currency_card):
        for uid in ("", " ", None, 123):
            with pytest.raises(ValueError):
                method(uid)


def test_corporate_action_calendars_on_pinned_sdk(local_broker):
    from datetime import timedelta
    from decimal import Decimal
    from tinvest_devkit.corporate_actions import BondEventKind

    calls, channels, _, _, responses = local_broker
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    end = start + timedelta(days=30)
    zone = timezone(timedelta(hours=3))
    coupons = instruments_pb2.GetBondCouponsResponse()
    coupon = coupons.events.add(figi="figi", coupon_number=3, coupon_type=2)
    coupon.coupon_date.FromDatetime(start)
    coupon.pay_one_bond.currency, coupon.pay_one_bond.nano = "rub", 125000001
    dividends = instruments_pb2.GetDividendsResponse()
    dividend = dividends.dividends.add(dividend_type="Cancelled")
    dividend.record_date.FromDatetime(start)
    dividend.payment_date.FromDatetime(end + timedelta(days=10))
    dividend.dividend_net.currency, dividend.dividend_net.units = "usd", 2
    dividends.dividends.add().CopyFrom(dividend)
    bond = instruments_pb2.GetBondEventsResponse()
    item = bond.events.add(instrument_id="figi", event_type=3, event_number=4,
                           execution="unknown", operation_type="raw-operation")
    item.event_date.FromDatetime(end)
    item.pay_one_bond.currency, item.pay_one_bond.units = "rub", 500
    item.money_flow_val.currency, item.money_flow_val.units = "rub", 100000
    item.value.units = 50
    responses.update(GetBondCoupons=coupons, GetDividends=dividends, GetBondEvents=bond)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as child:
        c = child.get_bond_coupons("bond", from_=start.astimezone(zone),
                                   to=end, expected_figi="figi")
        d = child.get_dividends("share", from_=start, to=end)
        b = child.get_bond_events("bond", from_=start, to=end,
                                  kind=BondEventKind.MATURITY, expected_response_id="figi")
        assert c.filter_basis == "coupon_date" and c.window.from_ == start
        assert c.events[0].pay_one_bond.value == Decimal("0.125000001")
        assert c.events[0].fix_date is None and c.events[0].coupon_type == 2
        assert d.filter_basis == "record_date" and d.window.requested_instrument_uid == "share"
        assert d.events[0].payment_date > d.window.to
        assert d.events[0].dividend_type == "Cancelled"
        assert d.events[0].dividend_net.currency == "usd"
        assert len(d.events) == 2 and d.events[0] == d.events[1]
        assert b.requested_kind is BondEventKind.MATURITY
        assert b.events[0].returned_instrument_id == "figi"
        assert b.events[0].operation_type == "raw-operation"
        assert b.events[0].pay_one_bond.value == Decimal(500)
        assert b.events[0].money_flow_val.value == Decimal(100000)
        assert b.events[0].real_pay_date is None
    assert len(channels) == 1
    assert [row[0] for row in calls] == ["GetBondCoupons", "GetDividends", "GetBondEvents"]
    assert [row[1].instrument_id for row in calls] == ["bond", "share", "bond"]
    assert all(getattr(row[1], "from").ToDatetime(tzinfo=timezone.utc) == start for row in calls)
    assert all(row[1].to.ToDatetime(tzinfo=timezone.utc) == end for row in calls)
    assert calls[2][1].type == 3


def test_corporate_actions_reject_identity_and_kind_mismatch(local_broker):
    from datetime import timedelta
    from tinvest_devkit.corporate_actions import BondEventKind

    _, _, _, _, responses = local_broker
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    coupons = instruments_pb2.GetBondCouponsResponse()
    coupons.events.add(figi="other")
    bond = instruments_pb2.GetBondEventsResponse()
    row = bond.events.add(instrument_id="other", event_type=3)
    responses.update(GetBondCoupons=coupons, GetBondEvents=bond)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with pytest.raises(ValueError, match="coupon FIGI"):
        client.get_bond_coupons("bond", from_=start, to=end, expected_figi="figi")
    with pytest.raises(ValueError, match="instrument identity"):
        client.get_bond_events("bond", from_=start, to=end, kind=BondEventKind.MATURITY)
    row.instrument_id = "bond"
    with pytest.raises(ValueError, match="event type"):
        client.get_bond_events("bond", from_=start, to=end, kind=BondEventKind.CALL)
    del bond.events[:]
    assert client.get_bond_events("bond", from_=start, to=end,
                                  kind=BondEventKind.CALL).events == ()


@pytest.mark.parametrize("case", ["naive", "reverse", "too_long", "uid", "kind", "alias"])
def test_corporate_action_invalid_inputs_before_rpc(case):
    from datetime import timedelta
    from tinvest_devkit.corporate_actions import BondEventKind

    def forbidden(*args):
        pytest.fail("invalid corporate action input reached transport")
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    end = start + timedelta(days=366)
    uid, kind, alias = "bond", BondEventKind.COUPON, None
    if case == "naive":
        start = start.replace(tzinfo=None)
    elif case == "reverse":
        end = start
    elif case == "too_long":
        end += timedelta(seconds=1)
    elif case == "uid":
        uid = ""
    elif case == "kind":
        kind = 1
    else:
        alias = " "
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError):
        client.get_bond_events(uid, from_=start, to=end, kind=kind, expected_response_id=alias)


def test_share_etf_future_cards_on_pinned_sdk(local_broker):
    from decimal import Decimal

    calls, channels, _, _, responses = local_broker
    share = instruments_pb2.ShareResponse()
    item = share.instrument
    item.uid, item.currency, item.asset_uid, item.lot = "share", "rub", "asset", 10
    item.share_type, item.issue_size, item.issue_size_plan = 2, 123, 456
    item.nominal.currency, item.nominal.nano = "rub", 125000001
    item.div_yield_flag = item.short_enabled_flag = item.for_iis_flag = True
    item.required_tests.extend(["synthetic-test"])
    item.first_1min_candle_date.FromDatetime(datetime(2020, 1, 1, tzinfo=timezone.utc))
    etf = instruments_pb2.EtfResponse()
    item = etf.instrument
    item.uid, item.focus_type, item.rebalancing_freq = "etf", "equity", "Quarterly"
    item.fixed_commission.nano = 125000000
    item.num_shares.units = 123456
    future = instruments_pb2.FutureResponse()
    item = future.instrument
    item.uid, item.position_uid, item.basic_asset_position_uid = "future", "position", "underlying-position"
    item.basic_asset, item.futures_type, item.asset_type = "SYN", "cash_settlement", "index"
    item.basic_asset_size.units = 100
    item.initial_margin_on_buy.currency, item.initial_margin_on_buy.units = "rub", 1000
    item.initial_margin_on_sell.currency, item.initial_margin_on_sell.units = "usd", 200
    item.min_price_increment.nano = 100000000
    item.min_price_increment_amount.nano = 500000000
    item.expiration_date.FromDatetime(datetime(2027, 1, 1, tzinfo=timezone.utc))
    responses.update(ShareBy=share, EtfBy=etf, FutureBy=future)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as child:
        a = child.get_share_card("share")
        e = child.get_etf_card("etf")
        f = child.get_future_card("future")
        assert a.share_type == 2 and a.issue_size_plan == 456
        assert a.nominal.value == Decimal("0.125000001") and a.div_yield_flag
        assert a.reference.required_tests == ("synthetic-test",)
        assert a.reference.short_enabled and a.reference.for_iis
        assert a.reference.asset_uid == "asset"
        assert a.reference.first_minute_candle_date == datetime(2020, 1, 1, tzinfo=timezone.utc)
        assert a.reference.first_daily_candle_date is None
        assert e.fixed_commission == Decimal("0.125") and e.num_shares == Decimal(123456)
        assert e.rebalancing_freq == "Quarterly" and e.focus_type == "equity"
        assert f.reference.asset_uid is None and f.reference.position_uid == "position"
        assert f.basic_asset_position_uid == "underlying-position"
        assert f.basic_asset_size == Decimal(100) and f.futures_type == "cash_settlement"
        assert f.initial_margin_on_buy.currency == "rub" and f.initial_margin_on_sell.currency == "usd"
        assert f.min_price_increment_amount == Decimal("0.5")
        assert f.expiration_date == datetime(2027, 1, 1, tzinfo=timezone.utc)
        assert f.last_trade_date is None
    assert len(channels) == 1
    assert [(row[0], row[1].id_type, row[1].id) for row in calls] == [
        ("ShareBy", 3, "share"), ("EtfBy", 3, "etf"), ("FutureBy", 3, "future")]


def test_share_etf_future_card_identity_and_input_guard(local_broker):
    calls, _, _, _, _ = local_broker
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    methods = (client.get_share_card, client.get_etf_card, client.get_future_card)
    for method in methods:
        with pytest.raises(ValueError, match="instrument_uid"):
            method(" ")
    assert calls == []
    for method in methods:
        with pytest.raises(ValueError, match="different instrument"):
            method("uid")
    assert len(calls) == 3


def test_specialized_derivatives_and_indicatives_on_pinned_sdk(local_broker):
    from decimal import Decimal

    calls, channels, _, _, responses = local_broker
    option = instruments_pb2.OptionResponse()
    item = option.instrument
    item.uid, item.basic_asset_position_uid = "option", "underlying-position"
    item.strike_price.currency, item.strike_price.units = "rub", 100
    item.expiration_date.FromDatetime(datetime(2027, 1, 1, tzinfo=timezone.utc))
    chain = instruments_pb2.OptionsResponse()
    chain.instruments.add().CopyFrom(item)
    note = instruments_pb2.StructuredNoteResponse()
    item = note.instrument
    item.uid, item.asset_uid, item.type = "note", "note-asset", "synthetic"
    item.safety_barrier.units = 80
    item.observation_principle = 1
    item.basic_assets.add(uid="asset", type=4).initial_price.units = 101
    getattr(item, "yield").add(type=2).value.nano = 125000001
    item.limit_order_available_flag = True
    dfa = instruments_pb2.DfaResponse(uid="dfa", type="debt_dfa", lot=1)
    dfa.nominal.currency, dfa.nominal.units = "rub", 1000
    dfa.basic_assets.add(uid="asset")
    dfa.forecast_yield.min_value.units, dfa.forecast_yield.max_value.units = 10, 12
    dfa.aci_value.nano = 125000000
    dfa.market_order_available_flag = True
    dfas = instruments_pb2.DfasResponse()
    dfas.instruments.add().CopyFrom(dfa)
    indices = instruments_pb2.IndicativesResponse()
    index = indices.instruments.add(uid="index", instrument_kind=9)
    index.index_composition.add(uid="share").weight.nano = 125000001
    responses.update(OptionBy=option, OptionsBy=chain, StructuredNoteBy=note,
                     DfaBy=dfa, Dfas=dfas, Indicatives=indices)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with client.session() as child:
        o = child.get_option_card("option")
        assert child.get_option_chain("asset").options == (o,)
        assert o.strike_price == Decimal(100) and o.basic_asset_position_uid == "underlying-position"
        n = child.get_structured_note_card("note")
        assert n.reference.asset_uid == "note-asset" and n.reference.blocked_tca is None
        assert n.safety_barrier == Decimal(80) and n.observation_principle == 1
        assert n.basic_assets[0].asset_uid == "asset"
        assert n.yields[0].value == Decimal("0.125000001")
        assert n.order_types.limit and not n.order_types.market
        d = child.get_dfa_card("dfa")
        assert child.list_dfa_cards() == (d,)
        assert d.nominal.value == Decimal(1000) and d.basic_asset_uids == ("asset",)
        assert (d.forecast_yield_min, d.forecast_yield_max) == (Decimal(10), Decimal(12))
        assert d.aci_value == Decimal("0.125") and d.order_types.market
        assert not hasattr(d, "figi") and not hasattr(d, "trading_status")
        i, = child.list_indicatives()
        assert i.instrument_kind == 9 and not hasattr(i, "lot")
        assert i.index_composition[0].weight_percent == Decimal("0.125000001")
    assert len(channels) == 1
    assert [row[0] for row in calls] == [
        "OptionBy", "OptionsBy", "StructuredNoteBy", "DfaBy", "Dfas", "Indicatives"]
    assert [(calls[i][1].id_type, calls[i][1].id) for i in (0, 2, 3)] == [
        (3, "option"), (3, "note"), (3, "dfa")]


def test_specialized_derivatives_identity_and_duplicate_guard(local_broker):
    calls, _, _, _, responses = local_broker
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    for method in (client.get_option_card, client.get_structured_note_card, client.get_dfa_card):
        with pytest.raises(ValueError, match="instrument_uid"):
            method("")
    assert calls == []
    for method in (client.get_option_card, client.get_structured_note_card, client.get_dfa_card):
        with pytest.raises(ValueError, match="different instrument"):
            method("uid")
    dfas = instruments_pb2.DfasResponse()
    dfas.instruments.add(uid="duplicate")
    dfas.instruments.add(uid="duplicate")
    indices = instruments_pb2.IndicativesResponse()
    indices.instruments.add(uid="duplicate")
    indices.instruments.add(uid="duplicate")
    responses.update(Dfas=dfas, Indicatives=indices)
    with pytest.raises(ValueError, match="duplicate digital asset"):
        client.list_dfa_cards()
    with pytest.raises(ValueError, match="duplicate indicative"):
        client.list_indicatives()
    del dfas.instruments[:]
    del indices.instruments[:]
    assert client.list_dfa_cards() == client.list_indicatives() == ()


def test_all_position_classes_and_identity_on_pinned_sdk(local_broker):
    from decimal import Decimal

    calls, channels, _, _, responses = local_broker
    account_id = "synthetic-account"
    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id=account_id, name="Synthetic", type=1, status=2)
    positions = operations_pb2.PositionsResponse(account_id=account_id, limits_loading_in_progress=True)
    positions.money.add(currency="rub", units=100)
    positions.blocked.add(currency="rub", units=10)
    positions.securities.add(instrument_uid="share", position_uid="sp", class_code="TEST",
                             exchange_blocked=True, balance=7, blocked=2)
    positions.futures.add(instrument_uid="future", position_uid="fp", figi="figi",
                          class_code="FUT", balance=-5, blocked=3)
    positions.options.add(instrument_uid="option", position_uid="op", class_code="OPT",
                          balance=-4, blocked=1)
    responses.update(GetAccounts=accounts, GetPositions=positions)
    client = TInvestReadClient(Settings(token="synthetic", account_id=account_id))
    with client.session() as child:
        scope = child.for_account(account_id)
        result = scope.get_positions()
        assert result.limits_loading_in_progress
        assert result.money[0].amount == Decimal(100) and result.blocked_money[0].amount == Decimal(10)
        security, = result.securities
        assert security.exchange_blocked and security.position_uid == "sp" and security.class_code == "TEST"
        future, = result.futures
        option, = result.options
        assert (future.instrument_uid, future.position_uid, future.figi) == ("future", "fp", "figi")
        assert future.balance == Decimal(-5) and future.blocked == Decimal(3)
        assert option.balance == Decimal(-4) and option.blocked == Decimal(1)
        assert option.position_uid == "op" and not hasattr(option, "figi")
        assert child.get_security_positions() == [security]
        assert scope.get_security_positions() == [security]
        positions.account_id = "other"
        from tinvest_devkit.client import AccountScopeError
        with pytest.raises(AccountScopeError, match="response account_id"):
            child.get_positions()
        with pytest.raises(AccountScopeError, match="response account_id"):
            child.get_security_positions()
    assert len(channels) == 1
    assert all(row[1].account_id == account_id for row in calls if row[0] == "GetPositions")


def test_withdraw_limits_preserve_currency_and_request_context(local_broker):
    from decimal import Decimal
    from tinvest_devkit.models import MoneyPosition, WithdrawLimitsSnapshot

    calls, channels, _, _, responses = local_broker
    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id="default", name="Default", type=1, status=2)
    accounts.accounts.add(id="selected", name="Selected", type=1, status=2)
    limits = operations_pb2.WithdrawLimitsResponse()
    assert "account_id" not in limits.DESCRIPTOR.fields_by_name
    limits.money.add(currency="rub", units=100, nano=1)
    limits.money.add(currency="usd", units=3)
    limits.blocked.add(currency="rub", units=7, nano=2)
    limits.blocked_guarantee.add(currency="rub", units=-2, nano=-3)
    responses.update(GetAccounts=accounts, GetWithdrawLimits=limits)
    client = TInvestReadClient(Settings(token="synthetic", account_id="default"))
    with client.session() as child:
        scope = child.for_account("selected")
        actual = scope.get_withdraw_limits()
        assert actual == WithdrawLimitsSnapshot(
            "selected", (MoneyPosition("rub", Decimal("100.000000001")),
                         MoneyPosition("usd", Decimal("3"))),
            (MoneyPosition("rub", Decimal("7.000000002")),),
            (MoneyPosition("rub", Decimal("-2.000000003")),))
        responses["GetWithdrawLimits"] = operations_pb2.WithdrawLimitsResponse()
        assert child.get_withdraw_limits() == WithdrawLimitsSnapshot("default", (), (), ())
    assert [name for name, *_ in calls] == ["GetAccounts", "GetWithdrawLimits", "GetWithdrawLimits"]
    assert [request.account_id for _, request, *_ in calls[1:]] == ["selected", "default"]
    assert len(channels) == 1
    assert all(meta["authorization"] == "Bearer synthetic" for _, _, meta, _ in calls)


@pytest.mark.parametrize("account_id", ["", " ", "two ids", 42, False])
def test_withdraw_limits_reject_explicit_invalid_account(account_id):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid account opened a channel")
    client = TInvestReadClient(Settings(token="synthetic", account_id="default"),
                              client_factory=forbidden)
    with pytest.raises(ValueError, match="account_id"):
        client.get_withdraw_limits(account_id=account_id)


def test_withdraw_limits_requires_account_without_default():
    def forbidden(*args, **kwargs):
        pytest.fail("missing account opened a channel")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None),
                              client_factory=forbidden)
    with pytest.raises(ValueError, match="account_id"):
        client.get_withdraw_limits()


def _clearing_response():
    response = instruments_pb2.AssetResponse()
    asset = response.asset
    asset.uid = "asset"
    asset.type = 4
    asset.name = "Synthetic certificate"
    asset.security.type = "clearing_certificate"
    asset.security.isin = "SYNTHETIC"
    certificate = asset.security.clearing_certificate
    certificate.nominal.units = 123
    certificate.nominal.nano = 456
    certificate.nominal_currency = "rub"
    asset.instruments.add(uid="instrument", instrument_kind=8)
    return response


def test_clearing_certificate_wire_contract(local_broker, monkeypatch):
    from decimal import Decimal
    calls, channels, behavior, _, responses = local_broker
    forwarded = _capture_forwarded_timeouts(monkeypatch)
    responses["GetAssetBy"] = _clearing_response()
    behavior.append(grpc.StatusCode.UNAVAILABLE)
    client = TInvestReadClient(Settings(token="synthetic", account_id=None),
                               retry_delay_seconds=0, rpc_timeout_seconds=5)
    with client.session() as child:
        card = child.get_clearing_certificate("asset")
        assert card.asset_uid == "asset"
        assert card.name == "Synthetic certificate"
        assert card.isin == "SYNTHETIC"
        assert card.nominal == Decimal("123.000000456")
        assert card.nominal_currency == "rub"
        assert card.instruments[0].uid == "instrument"
        responses["GetAssetBy"].asset.security.clearing_certificate.nominal.Clear()
        responses["GetAssetBy"].asset.security.clearing_certificate.nominal.SetInParent()
        assert child.get_clearing_certificate("asset").nominal == Decimal(0)
    assert len(channels) == 1
    assert [row[0] for row in calls] == ["GetAssetBy"] * 3
    assert all(row[1].id == "asset" and row[2]["authorization"] == "Bearer synthetic"
               for row in calls)
    assert forwarded == [5.0] * 3


@pytest.mark.parametrize("defect", ["missing_asset", "wrong_uid", "wrong_type", "wrong_oneof",
                                    "missing_nominal", "missing_currency", "duplicate_instrument"])
def test_clearing_certificate_rejects_malformed_response(local_broker, defect):
    _, _, _, _, responses = local_broker
    response = _clearing_response()
    asset = response.asset
    if defect == "missing_asset":
        response.ClearField("asset")
    elif defect == "wrong_uid":
        asset.uid = "other"
    elif defect == "wrong_type":
        asset.security.type = "share"
    elif defect == "wrong_oneof":
        asset.security.share.SetInParent()
    elif defect == "missing_nominal":
        asset.security.clearing_certificate.ClearField("nominal")
    elif defect == "missing_currency":
        asset.security.clearing_certificate.nominal_currency = ""
    else:
        asset.instruments.add(uid="instrument")
    responses["GetAssetBy"] = response
    client = TInvestReadClient(Settings(token="synthetic", account_id=None))
    with pytest.raises(ValueError):
        client.get_clearing_certificate("asset")


@pytest.mark.parametrize("uid", ["", " ", None, "asset uid"])
def test_clearing_certificate_rejects_bad_uid_before_transport(uid):
    def forbidden(*args):
        pytest.fail("invalid asset UID reached transport")
    client = TInvestReadClient(Settings(token="synthetic", account_id=None), client_factory=forbidden)
    with pytest.raises(ValueError, match="asset_uid"):
        client.get_clearing_certificate(uid)


def test_default_portfolio_preserves_wire_presence(local_broker, monkeypatch):
    from decimal import Decimal
    calls, channels, behavior, _, responses = local_broker
    forwarded = _capture_forwarded_timeouts(monkeypatch)
    response = operations_pb2.PortfolioResponse(account_id="account")
    position = response.positions.add(instrument_uid="physical")
    position.average_position_price_pt.SetInParent()
    response.virtual_positions.add(instrument_uid="virtual").expire_date.SetInParent()
    responses["GetPortfolio"] = response
    behavior.append(grpc.StatusCode.UNAVAILABLE)
    client = TInvestReadClient(Settings(token="synthetic", account_id="account"),
                               retry_delay_seconds=0, rpc_timeout_seconds=5)
    with client.session() as child:
        snapshot = child.get_portfolio()
        assert snapshot.positions[0].current_nkd is None
        assert snapshot.positions[0].average_position_price_pt == Decimal(0)
        assert "var_margin" in snapshot.positions[0].missing_message_fields
        assert snapshot.virtual_positions[0].expire_date == datetime(1970, 1, 1, tzinfo=timezone.utc)
        assert "total_amount_portfolio" in snapshot.missing_message_fields
        responses["GetPortfolio"].account_id = "other"
        with pytest.raises(ValueError, match="account"):
            child.get_portfolio()
    assert len(channels) == 1
    assert [row[0] for row in calls] == ["GetPortfolio"] * 3
    assert all(row[1].account_id == "account" and row[2]["authorization"] == "Bearer synthetic"
               for row in calls)
    assert forwarded == [5.0] * 3


def test_broker_report_wire_read_only(local_broker):
    from tinvest_devkit.broker_reports import ReportTime, BrokerReportError
    calls, channels, _, _, responses = local_broker
    response = operations_pb2.BrokerReportResponse()
    report = response.get_broker_report_response
    report.task_id = "synthetic-task"
    report.itemsCount = 1
    report.pagesCount = 1
    row = report.broker_report.add(trade_id="trade", order_id="order", quantity=3)
    row.price.currency = "rub"
    row.price.units = 9007199254740993
    row.price.nano = 1
    row.trade_datetime.nanos = 123456789
    row.aci_value.SetInParent()
    responses["GetBrokerReport"] = response
    client = TInvestReadClient(Settings(token="synthetic-token"), retry_attempts=1)
    result = client.get_broker_report("synthetic-task")
    assert result.pages_read == 1 and len(result.rows) == 1
    item = result.rows[0]
    assert str(item.price.value) == "9007199254740993.000000001"
    assert item.price.currency == "rub"
    assert item.trade_datetime == ReportTime(0, 123456789)
    assert item.aci_value == 0 and item.repo_rate is None
    assert item.broker_commission is None and item.clear_value_date is None
    assert len(calls) == 1
    method, request, meta, deadline = calls[0]
    assert method == "GetBrokerReport"
    assert request.WhichOneof("payload") == "get_broker_report_request"
    assert request.get_broker_report_request.task_id == "synthetic-task"
    assert request.get_broker_report_request.HasField("page")
    assert request.get_broker_report_request.page == 0
    assert meta["authorization"] == "Bearer synthetic-token" and deadline > 0
    assert not hasattr(client, "generate_broker_report")
    response.generate_broker_report_response.task_id = "unexpected"
    with pytest.raises(BrokerReportError, match="variant"):
        client.get_broker_report_page("synthetic-task")


def _report_generation_fixtures(responses, *, accounts=1, task_id="synthetic-task", variant=True):
    user_response = users_pb2.GetAccountsResponse()
    for _ in range(accounts):
        user_response.accounts.add(id="synthetic-account")
    responses["GetAccounts"] = user_response
    report = operations_pb2.BrokerReportResponse()
    if variant:
        report.generate_broker_report_response.SetInParent()
        report.generate_broker_report_response.task_id = task_id
    else:
        report.get_broker_report_response.SetInParent()
    responses["GetBrokerReport"] = report


def _submit_synthetic_report():
    from tinvest_devkit.report_tasks import request_broker_report
    return request_broker_report(
        Settings(token="synthetic-token"), account_id="synthetic-account",
        from_=datetime(2026, 1, 1, tzinfo=timezone.utc),
        to=datetime(2026, 1, 2, tzinfo=timezone.utc),
        confirm=True, rpc_timeout_seconds=5)


def test_report_generation_is_explicit_and_single_call(local_broker):
    calls, channels, _, _, responses = local_broker
    _report_generation_fixtures(responses)
    result = _submit_synthetic_report()
    assert result.task_id == "synthetic-task"
    assert result.requested_account_id == "synthetic-account"
    assert [name for name, *_ in calls] == ["GetAccounts", "GetBrokerReport"]
    _, request, metadata, deadline = calls[1]
    assert request.WhichOneof("payload") == "generate_broker_report_request"
    payload = request.generate_broker_report_request
    assert payload.account_id == "synthetic-account"
    assert getattr(payload, "from").ToDatetime(tzinfo=timezone.utc) == result.from_
    assert payload.to.ToDatetime(tzinfo=timezone.utc) == result.to
    assert metadata["authorization"] == "Bearer synthetic-token" and deadline > 0
    assert len(channels) == 1
    with pytest.raises(ValueError):
        channels[0].unary_unary("/unused")(b"", timeout=0.1)
    assert not hasattr(TInvestReadClient, "request_broker_report")


@pytest.mark.parametrize("accounts", [0, 2])
def test_report_generation_requires_unique_account(local_broker, accounts):
    from tinvest_devkit.report_tasks import ReportTaskNotSubmitted
    calls, _, _, _, responses = local_broker
    _report_generation_fixtures(responses, accounts=accounts)
    with pytest.raises(ReportTaskNotSubmitted):
        _submit_synthetic_report()
    assert [name for name, *_ in calls] == ["GetAccounts"]


@pytest.mark.parametrize("variant,task_id", [(False, "ignored"), (True, ""), (True, "bad task")])
def test_report_generation_bad_ack_is_uncertain(local_broker, variant, task_id):
    from tinvest_devkit.report_tasks import ReportTaskUncertain
    calls, _, _, _, responses = local_broker
    _report_generation_fixtures(responses, task_id=task_id, variant=variant)
    with pytest.raises(ReportTaskUncertain):
        _submit_synthetic_report()
    assert [name for name, *_ in calls] == ["GetAccounts", "GetBrokerReport"]


def test_filtered_orders_wire_window(local_broker):
    from tinvest_devkit.client import AccountReadScope
    from tinvest_devkit.models import Account
    from tinvest_devkit.order_reads import OrderStatus
    calls, _, _, _, responses = local_broker
    account_response = users_pb2.GetAccountsResponse()
    account_response.accounts.add(id="synthetic-account", name="Synthetic", type=1, status=2)
    responses["GetAccounts"] = account_response
    response = orders_pb2.GetOrdersResponse()
    row = response.orders.add(order_id="order", execution_report_status=1,
                              lots_requested=2, lots_executed=2)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 1, tzinfo=timezone.utc)
    row.order_date.FromDatetime(start)
    row.order_date.nanos = 123456789
    row.initial_order_price.SetInParent()
    stage = row.stages.add(trade_id="trade", quantity=2)
    stage.execution_time.SetInParent()
    responses["GetOrders"] = response
    client = TInvestReadClient(Settings(token="synthetic-token"), retry_attempts=1)
    scope = client.for_account("synthetic-account")
    result = scope.get_orders_in_window(from_=start, to=end, statuses=(OrderStatus.FILL,))
    assert result.requested_account_id == "synthetic-account"
    assert len(result.orders) == 1
    item = result.orders[0]
    assert item.order_date_nanos == 123456789 and item.order_date.microsecond == 123456
    assert "executed_commission" in item.missing_message_fields
    assert "initial_order_price" not in item.missing_message_fields
    assert item.fills[0].execution_time_nanos == 0
    assert "price" in item.fills[0].missing_message_fields
    assert [name for name, *_ in calls] == ["GetAccounts", "GetOrders"]
    request = calls[1][1]
    assert request.account_id == "synthetic-account" and request.HasField("advanced_filters")
    filters = request.advanced_filters
    assert getattr(filters, "from").ToDatetime(tzinfo=timezone.utc) == start
    assert filters.to.ToDatetime(tzinfo=timezone.utc) == end
    assert list(filters.execution_status) == [1]
