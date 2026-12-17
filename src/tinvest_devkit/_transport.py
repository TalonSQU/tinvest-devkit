"""Bounded unary transport for the exact pinned SDK; no SDK Client error-hub setup."""
from __future__ import annotations

import math
from collections import namedtuple
from contextlib import contextmanager
from dataclasses import dataclass, fields
from datetime import datetime

import grpc
from t_tech.invest.channels import create_channel
from t_tech.invest.metadata import get_metadata
from t_tech.invest import CandleInterval, GetOperationsByCursorRequest, InstrumentIdType
from t_tech.invest._grpc_helpers import PLACEHOLDER
from t_tech.invest._errors import handle_request_error
from t_tech.invest.grpc import instruments_pb2, instruments_pb2_grpc
from t_tech.invest.grpc import operations_pb2, operations_pb2_grpc, orders_pb2, orders_pb2_grpc
from t_tech.invest.grpc import instruments, marketdata, operations, orders, stoporders, users

from tinvest_devkit._sdk_logging import safe_sdk_call

DEFAULT_RPC_TIMEOUT_SECONDS = 10.0


def validate_rpc_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("rpc_timeout_seconds must be finite and positive")
    try:
        valid = math.isfinite(timeout) and timeout > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("rpc_timeout_seconds must be finite and positive")
    return float(timeout)


class _CallDetails(
    namedtuple("_CallDetails", (
        "method", "timeout", "metadata", "credentials",
        "wait_for_ready", "compression",
    )),
    grpc.ClientCallDetails,
):
    pass


class _DeadlineInterceptor(grpc.UnaryUnaryClientInterceptor):
    def __init__(self, timeout: float):
        self.timeout = validate_rpc_timeout(timeout)

    def intercept_unary_unary(self, continuation, client_call_details, request):
        details = client_call_details
        timeout = (
            self.timeout if details.timeout is None
            else min(self.timeout, details.timeout)
        )
        return continuation(_CallDetails(
            details.method, timeout, details.metadata, details.credentials,
            details.wait_for_ready, details.compression,
        ), request)


class _UsersRead:
    def __init__(self, channel, metadata):
        self._service = users.UsersService(channel, metadata)

    @safe_sdk_call
    def get_accounts(self):
        return self._service.get_accounts(users.GetAccountsRequest())


class _InstrumentsRead:
    def __init__(self, channel, metadata):
        self._service = instruments.InstrumentsService(channel, metadata)
        self._channel = channel
        self._metadata = metadata

    @safe_sdk_call
    def get_instrument_by(self, *, id_type: InstrumentIdType, id: str):
        return self._service.get_instrument_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(int(id_type)), id=id,
        ))

    @safe_sdk_call
    def option_by(self, *, instrument_id: str):
        return self._service.option_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def structured_note_by(self, *, instrument_id: str):
        return self._service.structured_note_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def dfa_by(self, *, instrument_id: str):
        return self._service.dfa_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def dfas(self):
        return self._service.dfas(instruments.DfasRequest())

    @safe_sdk_call
    def indicatives(self):
        return self._service.indicatives(instruments.IndicativesRequest())

    @safe_sdk_call
    def share_by(self, *, instrument_id: str):
        return self._service.share_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def etf_by(self, *, instrument_id: str):
        return self._service.etf_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def future_by(self, *, instrument_id: str):
        return self._service.future_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def bond_by(self, *, instrument_id: str):
        return self._service.bond_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def currency_by(self, *, instrument_id: str):
        return self._service.currency_by(instruments.InstrumentRequest(
            id_type=instruments.InstrumentIdType(3), id=instrument_id))

    @safe_sdk_call
    def get_bond_coupons(self, *, instrument_id: str, from_: datetime, to: datetime):
        return self._service.get_bond_coupons(instruments.GetBondCouponsRequest(
            instrument_id=instrument_id, from_=from_, to=to))

    @safe_sdk_call
    def get_dividends(self, *, instrument_id: str, from_: datetime, to: datetime):
        return self._service.get_dividends(instruments.GetDividendsRequest(
            instrument_id=instrument_id, from_=from_, to=to))

    @safe_sdk_call
    def get_bond_events(self, *, instrument_id: str, from_: datetime, to: datetime, kind: int):
        return self._service.get_bond_events(instruments.GetBondEventsRequest(
            instrument_id=instrument_id, from_=from_, to=to,
            type=instruments.GetBondEventsRequest.EventType(kind)))

    @safe_sdk_call
    @handle_request_error("GetAssetBy")
    def get_clearing_certificate(self, *, asset_uid: str):
        # The SDK's generated dataclass loses presence of nominal and oneof
        # fields. Use its pinned protobuf stub on the same bounded channel.
        stub = instruments_pb2_grpc.InstrumentsServiceStub(self._channel)
        return stub.GetAssetBy(
            instruments_pb2.AssetRequest(id=asset_uid), metadata=self._metadata)

    @safe_sdk_call
    def get_assets(self, *, scope: int, kind: int | None):
        fields = {"instrument_status": instruments.InstrumentStatus(scope)}
        if kind is not None:
            fields["instrument_type"] = instruments.InstrumentType(kind)
        return self._service.get_assets(instruments.AssetsRequest(**fields))

    @safe_sdk_call
    def options_by(self, *, basic_asset_uid: str):
        return self._service.options_by(
            instruments.FilterOptionsRequest(basic_asset_uid=basic_asset_uid))

    @safe_sdk_call
    def trading_schedules(self, *, exchange: str, from_: datetime, to: datetime):
        return self._service.trading_schedules(instruments.TradingSchedulesRequest(
            exchange=exchange, from_=from_, to=to))

    @safe_sdk_call
    def get_futures_margin(self, *, instrument_id: str):
        return self._service.get_futures_margin(
            instruments.GetFuturesMarginRequest(instrument_id=instrument_id))

    @safe_sdk_call
    def find_instrument(self, *, query: str):
        return self._service.find_instrument(instruments.FindInstrumentRequest(query=query))


class _MarketRead:
    def __init__(self, channel, metadata):
        self._service = marketdata.MarketDataService(channel, metadata)

    @safe_sdk_call
    def get_last_prices(self, *, instrument_id: list[str]):
        return self._service.get_last_prices(
            marketdata.GetLastPricesRequest(instrument_id=instrument_id)
        )

    @safe_sdk_call
    def get_order_book(self, *, instrument_id: str, depth: int):
        return self._service.get_order_book(
            marketdata.GetOrderBookRequest(instrument_id=instrument_id, depth=depth))

    @safe_sdk_call
    def get_trading_status(self, *, instrument_id: str):
        return self._service.get_trading_status(
            marketdata.GetTradingStatusRequest(instrument_id=instrument_id))

    @safe_sdk_call
    def get_last_trades(self, *, instrument_id: str, from_: datetime, to: datetime,
                        source: int):
        return self._service.get_last_trades(marketdata.GetLastTradesRequest(
            instrument_id=instrument_id, from_=from_, to=to,
            trade_source=marketdata.TradeSourceType(source)))

    @safe_sdk_call
    def get_close_prices(self, *, instrument_ids: tuple[str, ...]):
        return self._service.get_close_prices(marketdata.GetClosePricesRequest(
            instruments=[marketdata.InstrumentClosePriceRequest(instrument_id=uid)
                         for uid in instrument_ids]))

    @safe_sdk_call
    def get_candles(self, *, instrument_id: str, from_: datetime, to: datetime,
                    interval: CandleInterval, limit: int | None = None):
        return self._service.get_candles(marketdata.GetCandlesRequest(
            instrument_id=instrument_id, from_=from_, to=to,
            interval=marketdata.CandleInterval(int(interval)), limit=limit,
        ))


class _OperationsRead:
    def __init__(self, channel, metadata):
        self._service = operations.OperationsService(channel, metadata)
        self._channel = channel
        self._metadata = metadata

    @safe_sdk_call
    def get_operations_by_cursor(self, request: GetOperationsByCursorRequest):
        # The public custom-factory contract still receives the legacy request.
        # Transfer explicit values into the generated request; do not turn
        # absent optional fields into zero/false or serialize PLACEHOLDER.
        values = {}
        for field in fields(operations.GetOperationsByCursorRequest):
            value = getattr(request, field.name, PLACEHOLDER)
            if value is not PLACEHOLDER:
                values[field.name] = value
        if values.get("state") is not None:
            values["state"] = operations.OperationState(int(values["state"]))
        if values.get("operation_types") is not None:
            values["operation_types"] = [
                operations.OperationType(int(value)) for value in values["operation_types"]
            ]
        return self._service.get_operations_by_cursor(
            operations.GetOperationsByCursorRequest(**values)
        )

    @safe_sdk_call
    def get_positions(self, *, account_id: str):
        return self._service.get_positions(operations.PositionsRequest(account_id=account_id))

    @safe_sdk_call
    def get_withdraw_limits(self, *, account_id: str):
        return self._service.get_withdraw_limits(
            operations.WithdrawLimitsRequest(account_id=account_id))

    @safe_sdk_call
    @handle_request_error("GetPortfolio")
    def get_portfolio(self, *, account_id: str):
        # The generated SDK dataclass collapses absent nested money/quotation
        # messages and timestamps. Keep the pinned wire message for mapping.
        stub = operations_pb2_grpc.OperationsServiceStub(self._channel)
        return stub.GetPortfolio(
            operations_pb2.PortfolioRequest(account_id=account_id), metadata=self._metadata)

    @safe_sdk_call
    @handle_request_error("GetBrokerReport")
    def get_broker_report_page(self, *, task_id: str, page: int):
        # Only the read oneof is constructible here. Preserve nested messages.
        request = operations_pb2.BrokerReportRequest(
            get_broker_report_request=operations_pb2.GetBrokerReportRequest(
                task_id=task_id, page=page))
        stub = operations_pb2_grpc.OperationsServiceStub(self._channel)
        return stub.GetBrokerReport(request, metadata=self._metadata)


class _OrderReads:
    """Explicit read-only entry points; instantiate SDK services only on demand."""

    def __init__(self, channel, metadata):
        self._channel = channel
        self._metadata = metadata

    @safe_sdk_call
    def get_active_orders(self, *, account_id: str):
        return orders.OrdersService(self._channel, self._metadata).get_orders(
            orders.GetOrdersRequest(account_id=account_id))

    @safe_sdk_call
    @handle_request_error("GetOrders")
    def get_orders_in_window(self, *, account_id: str, from_: datetime, to: datetime,
                             statuses: tuple[int, ...]):
        request = orders_pb2.GetOrdersRequest(account_id=account_id)
        filters = request.advanced_filters
        getattr(filters, "from").FromDatetime(from_)
        filters.to.FromDatetime(to)
        filters.execution_status.extend(statuses)
        return orders_pb2_grpc.OrdersServiceStub(self._channel).GetOrders(
            request, metadata=self._metadata)

    @safe_sdk_call
    def get_order_state(self, *, account_id: str, order_id: str, id_kind: int,
                        price_kind: int):
        return orders.OrdersService(self._channel, self._metadata).get_order_state(
            orders.GetOrderStateRequest(account_id=account_id, order_id=order_id,
                                        order_id_type=orders.OrderIdType(id_kind),
                                        price_type=orders.PriceType(price_kind)))

    @safe_sdk_call
    def get_active_stop_orders(self, *, account_id: str):
        return stoporders.StopOrdersService(self._channel, self._metadata).get_stop_orders(
            stoporders.GetStopOrdersRequest(
                account_id=account_id,
                status=stoporders.StopOrderStatusOption.STOP_ORDER_STATUS_ACTIVE))


@dataclass(frozen=True, repr=False)
class _ReadServices:
    users: _UsersRead
    instruments: _InstrumentsRead
    market_data: _MarketRead
    operations: _OperationsRead
    order_reads: _OrderReads


@contextmanager
def open_read_services(token: str, *, timeout: float = DEFAULT_RPC_TIMEOUT_SECONDS):
    """Reuse pinned SDK TLS, metadata and unary adapters without global Sentry init.

    The default path does not set up SDK streaming; order reads are lazy. This is
    not a sandbox for other libraries, custom logging or externally configured
    telemetry. The channel closes on initialization failure and normal exit.
    """
    deadline = _DeadlineInterceptor(timeout)
    # Application retry remains the only configured RPC retry policy.
    with create_channel(options=[("grpc.enable_retries", 0)]) as channel:
        intercepted = grpc.intercept_channel(channel, deadline)
        metadata = get_metadata(token)
        yield _ReadServices(
            users=_UsersRead(intercepted, metadata),
            instruments=_InstrumentsRead(intercepted, metadata),
            market_data=_MarketRead(intercepted, metadata),
            operations=_OperationsRead(intercepted, metadata),
            order_reads=_OrderReads(intercepted, metadata),
        )
