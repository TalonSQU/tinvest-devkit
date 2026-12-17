from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from t_tech.invest import (
    HistoricCandle as SdkHistoricCandle,
    LastPrice as SdkLastPrice,
    MoneyValue,
    OperationItem,
    PortfolioResponse,
    PositionsResponse,
    Quotation,
)

from t_tech.invest._grpc_helpers import PLACEHOLDER
from t_tech.invest.grpc import operations_pb2
from t_tech.invest.grpc.operations import (
    PortfolioResponse as GeneratedPortfolioResponse,
    PositionsResponse as GeneratedPositionsResponse,
)

from tinvest_devkit.models import (
    HistoricCandle,
    FuturesPosition,
    OptionsPosition,
    Instrument,
    InstrumentCandidate,
    LastPrice,
    MoneyPosition,
    OrderBookLevel,
    OrderBookSnapshot,
    TradingStatus,
    Operation,
    PortfolioPosition,
    PortfolioSnapshot,
    PositionsSnapshot,
    SecurityPosition,
    Trade,
    WithdrawLimitsSnapshot,
    VirtualPortfolioPosition,
)


NANO_FACTOR = Decimal("1000000000")


def _decimal_from_parts(units: int, nano: int) -> Decimal:
    """Preserve the exact wire value independently of the caller's Decimal context."""
    total = units * 1_000_000_000 + nano
    scale = 9
    while scale and total % 10 == 0:
        total //= 10
        scale -= 1
    return Decimal(f"{total}e-{scale}")


def quotation_to_decimal(
    value: Quotation,
) -> Decimal:
    return _decimal_from_parts(value.units, value.nano)


def money_value_to_decimal(
    value: MoneyValue,
) -> Decimal:
    return _decimal_from_parts(value.units, value.nano)


def map_last_price(
    value: SdkLastPrice,
) -> LastPrice:
    return LastPrice(
        instrument_uid=value.instrument_uid,
        figi=value.figi,
        price=quotation_to_decimal(
            value.price
        ),
        timestamp=value.time,
        price_type=int(
            value.last_price_type
        ),
    )


def map_instrument_candidate(value) -> InstrumentCandidate:
    if not value.uid:
        raise ValueError("T-Invest instrument response has no canonical UID")
    return InstrumentCandidate(
        uid=value.uid,
        ticker=value.ticker,
        figi=value.figi or None,
        class_code=value.class_code,
        instrument_type=value.instrument_type,
        name=value.name,
        lot=int(value.lot),
        api_trade_available=bool(value.api_trade_available_flag),
        position_uid=value.position_uid or None,
    )


def map_instrument(value) -> Instrument:
    if not value.uid:
        raise ValueError("T-Invest instrument response has no canonical UID")
    return Instrument(
        uid=value.uid,
        ticker=value.ticker,
        figi=value.figi or None,
        class_code=value.class_code,
        instrument_type=value.instrument_type,
        name=value.name,
        lot=int(value.lot),
        currency=value.currency,
        min_price_increment=quotation_to_decimal(value.min_price_increment),
        api_trade_available=bool(value.api_trade_available_flag),
        position_uid=value.position_uid or None,
        exchange=getattr(value, "exchange", None) or None,
        asset_uid=getattr(value, "asset_uid", None) or None,
    )


def map_operation_item(
    item: OperationItem,
) -> Operation:
    trades = tuple(
        Trade(
            trade_id=trade.num,
            timestamp=trade.date,
            quantity=Decimal(
                trade.quantity
            ),
            price=money_value_to_decimal(
                trade.price
            ),
            currency=trade.price.currency,
        )
        for trade in item.trades_info.trades
    )

    return Operation(
        cursor=item.cursor,
        operation_id=item.id,
        timestamp=item.date,
        operation_type=int(item.type),
        state=int(item.state),
        name=item.name,
        description=item.description,
        instrument_uid=(
            item.instrument_uid or None
        ),
        figi=item.figi or None,
        quantity=Decimal(
            item.quantity
        ),
        quantity_done=Decimal(
            item.quantity_done
        ),
        payment=money_value_to_decimal(
            item.payment
        ),
        payment_currency=(
            item.payment.currency
        ),
        price=money_value_to_decimal(
            item.price
        ),
        price_currency=(
            item.price.currency
        ),
        commission=money_value_to_decimal(
            item.commission
        ),
        commission_currency=(
            item.commission.currency
        ),
        trades=trades,
    )

def map_security_position(
    security,
) -> SecurityPosition:
    return SecurityPosition(
        instrument_uid=security.instrument_uid,
        ticker=security.ticker,
        figi=security.figi,
        balance=Decimal(
            security.balance
        ),
        blocked=Decimal(
            security.blocked
        ),
        instrument_type=security.instrument_type,
        position_uid=security.position_uid or None,
        class_code=getattr(security, "class_code", None) or None,
        exchange_blocked=security.exchange_blocked,
    )


def map_money_position(
    value: MoneyValue,
) -> MoneyPosition:
    return MoneyPosition(
        currency=value.currency,
        amount=money_value_to_decimal(
            value
        ),
    )


def map_withdraw_limits(response, requested_account_id: str) -> WithdrawLimitsSnapshot:
    return WithdrawLimitsSnapshot(
        requested_account_id=requested_account_id,
        money=tuple(map_money_position(value) for value in response.money),
        blocked=tuple(map_money_position(value) for value in response.blocked),
        blocked_guarantee=tuple(map_money_position(value) for value in response.blocked_guarantee),
    )


def map_positions_response(
    response: PositionsResponse | GeneratedPositionsResponse,
) -> PositionsSnapshot:
    return PositionsSnapshot(
        account_id=response.account_id,
        money=tuple(
            map_money_position(value)
            for value in response.money
        ),
        blocked_money=tuple(
            map_money_position(value)
            for value in response.blocked
        ),
        securities=tuple(
            map_security_position(security)
            for security in response.securities
        ),
        limits_loading_in_progress=(
            response.limits_loading_in_progress
        ),
        futures=tuple(FuturesPosition(
            instrument_uid=value.instrument_uid, position_uid=value.position_uid or None,
            figi=value.figi or None, ticker=value.ticker,
            class_code=getattr(value, "class_code", None) or None,
            balance=Decimal(value.balance), blocked=Decimal(value.blocked),
        ) for value in response.futures),
        options=tuple(OptionsPosition(
            instrument_uid=value.instrument_uid, position_uid=value.position_uid or None,
            ticker=value.ticker, class_code=getattr(value, "class_code", None) or None,
            balance=Decimal(value.balance), blocked=Decimal(value.blocked),
        ) for value in response.options),
    )


_PORTFOLIO_WIRE_TYPES = (operations_pb2.PortfolioResponse, operations_pb2.PortfolioPosition,
                         operations_pb2.VirtualPortfolioPosition)


def _missing_message_fields(value, names: tuple[str, ...]) -> tuple[str, ...] | None:
    """None means that the adapter cannot attest wire presence."""
    if not isinstance(value, _PORTFOLIO_WIRE_TYPES):
        return None
    return tuple(name for name in names if not value.HasField(name))


def _optional_money(value, field: str) -> MoneyPosition | None:
    if isinstance(value, _PORTFOLIO_WIRE_TYPES) and not value.HasField(field):
        return None
    raw = getattr(value, field, None)
    return None if raw is None or raw is PLACEHOLDER else map_money_position(raw)


def _optional_quotation(value, field: str) -> Decimal | None:
    if isinstance(value, _PORTFOLIO_WIRE_TYPES) and not value.HasField(field):
        return None
    raw = getattr(value, field, None)
    return None if raw is None or raw is PLACEHOLDER else quotation_to_decimal(raw)


def _portfolio_class_code(value) -> str | None:
    raw = getattr(value, "class_code", None)
    return None if raw is PLACEHOLDER else raw or None


def map_virtual_portfolio_position(value) -> VirtualPortfolioPosition:
    date = value.expire_date
    if isinstance(value, operations_pb2.VirtualPortfolioPosition):
        date = date.ToDatetime(tzinfo=timezone.utc) if value.HasField("expire_date") else None
    elif date is PLACEHOLDER or date is None:
        date = None
    elif not isinstance(date, datetime) or date.utcoffset() is None:
        raise ValueError("invalid virtual position expiry")
    elif date == datetime(1970, 1, 1, tzinfo=timezone.utc):
        # The pinned SDK converts an absent Timestamp to epoch.
        date = None
    else:
        date = date.astimezone(timezone.utc)
    return VirtualPortfolioPosition(
        position_uid=value.position_uid, instrument_uid=value.instrument_uid,
        figi=value.figi, instrument_type=value.instrument_type, ticker=value.ticker,
        class_code=_portfolio_class_code(value), quantity=quotation_to_decimal(value.quantity),
        average_position_price=map_money_position(value.average_position_price),
        expected_yield=quotation_to_decimal(value.expected_yield),
        expected_yield_fifo=quotation_to_decimal(value.expected_yield_fifo),
        expire_date=date, current_price=map_money_position(value.current_price),
        average_position_price_fifo=map_money_position(value.average_position_price_fifo),
        daily_yield=map_money_position(value.daily_yield),
        missing_message_fields=_missing_message_fields(value, (
            "quantity", "average_position_price", "expected_yield", "expected_yield_fifo",
            "expire_date", "current_price", "average_position_price_fifo", "daily_yield",
        )),
    )


def map_portfolio_position(
    value,
) -> PortfolioPosition:
    return PortfolioPosition(
        instrument_uid=value.instrument_uid,
        position_uid=value.position_uid,
        ticker=value.ticker,
        figi=value.figi,
        instrument_type=value.instrument_type,
        quantity=quotation_to_decimal(
            value.quantity
        ),
        quantity_lots=quotation_to_decimal(
            value.quantity_lots
        ),
        blocked=value.blocked,
        blocked_lots=quotation_to_decimal(
            value.blocked_lots
        ),
        average_position_price=(
            money_value_to_decimal(
                value.average_position_price
            )
        ),
        average_position_price_currency=(
            value.average_position_price.currency
        ),
        average_position_price_fifo=(
            money_value_to_decimal(
                value.average_position_price_fifo
            )
        ),
        average_position_price_fifo_currency=(
            value.average_position_price_fifo.currency
        ),
        current_price=money_value_to_decimal(
            value.current_price
        ),
        current_price_currency=(
            value.current_price.currency
        ),
        expected_yield=quotation_to_decimal(
            value.expected_yield
        ),
        expected_yield_fifo=(
            quotation_to_decimal(
                value.expected_yield_fifo
            )
        ),
        daily_yield=money_value_to_decimal(
            value.daily_yield
        ),
        daily_yield_currency=(
            value.daily_yield.currency
        ),
        class_code=_portfolio_class_code(value),
        current_nkd=_optional_money(value, "current_nkd"),
        average_position_price_pt=_optional_quotation(value, "average_position_price_pt"),
        var_margin=_optional_money(value, "var_margin"),
        var_margin_settled=_optional_money(value, "var_margin_settled"),
        missing_message_fields=_missing_message_fields(value, (
            "quantity", "average_position_price", "expected_yield", "current_nkd",
            "average_position_price_pt", "current_price", "average_position_price_fifo",
            "quantity_lots", "blocked_lots", "var_margin", "expected_yield_fifo",
            "daily_yield", "var_margin_settled",
        )),
    )


def map_portfolio_response(
    response: PortfolioResponse | GeneratedPortfolioResponse | operations_pb2.PortfolioResponse,
) -> PortfolioSnapshot:
    virtual = getattr(response, "virtual_positions", PLACEHOLDER)
    if virtual is PLACEHOLDER or virtual is None:
        virtual = ()
    return PortfolioSnapshot(
        account_id=response.account_id,
        total_amount_shares=(
            money_value_to_decimal(
                response.total_amount_shares
            )
        ),
        total_amount_bonds=(
            money_value_to_decimal(
                response.total_amount_bonds
            )
        ),
        total_amount_etf=(
            money_value_to_decimal(
                response.total_amount_etf
            )
        ),
        total_amount_currencies=(
            money_value_to_decimal(
                response.total_amount_currencies
            )
        ),
        total_amount_futures=(
            money_value_to_decimal(
                response.total_amount_futures
            )
        ),
        total_amount_options=(
            money_value_to_decimal(
                response.total_amount_options
            )
        ),
        total_amount_sp=(
            money_value_to_decimal(
                response.total_amount_sp
            )
        ),
        total_amount_dfa=(
            money_value_to_decimal(
                response.total_amount_dfa
            )
        ),
        total_amount_portfolio=(
            money_value_to_decimal(
                response.total_amount_portfolio
            )
        ),
        currency=(
            response.total_amount_portfolio.currency
        ),
        expected_yield=quotation_to_decimal(
            response.expected_yield
        ),
        daily_yield=money_value_to_decimal(
            response.daily_yield
        ),
        daily_yield_currency=(
            response.daily_yield.currency
        ),
        daily_yield_relative=(
            quotation_to_decimal(
                response.daily_yield_relative
            )
        ),
        positions=tuple(
            map_portfolio_position(value)
            for value in response.positions
        ),
        virtual_positions=tuple(map_virtual_portfolio_position(value) for value in virtual),
        missing_message_fields=_missing_message_fields(response, (
            "total_amount_shares", "total_amount_bonds", "total_amount_etf",
            "total_amount_currencies", "total_amount_futures", "expected_yield",
            "total_amount_options", "total_amount_sp", "total_amount_portfolio",
            "daily_yield", "daily_yield_relative", "total_amount_dfa",
        )),
    )

def map_historic_candle(
    value: SdkHistoricCandle,
) -> HistoricCandle:
    return HistoricCandle(
        timestamp=value.time,
        open=quotation_to_decimal(
            value.open
        ),
        high=quotation_to_decimal(
            value.high
        ),
        low=quotation_to_decimal(
            value.low
        ),
        close=quotation_to_decimal(
            value.close
        ),
        volume=value.volume,
        is_complete=value.is_complete,
        candle_source=int(
            value.candle_source
        ),
        volume_buy=value.volume_buy,
        volume_sell=value.volume_sell,
    )


def map_order_book(value) -> OrderBookSnapshot:
    def levels(rows):
        return tuple(OrderBookLevel(quotation_to_decimal(row.price), row.quantity)
                     for row in rows)

    return OrderBookSnapshot(
        instrument_uid=value.instrument_uid, figi=value.figi,
        ticker=value.ticker, class_code=value.class_code, depth=value.depth,
        bids=levels(value.bids), asks=levels(value.asks),
        last_price=quotation_to_decimal(value.last_price),
        close_price=quotation_to_decimal(value.close_price),
        limit_up=quotation_to_decimal(value.limit_up),
        limit_down=quotation_to_decimal(value.limit_down),
        last_price_timestamp=value.last_price_ts,
        close_price_timestamp=value.close_price_ts,
        timestamp=value.orderbook_ts,
    )


def map_trading_status(value) -> TradingStatus:
    return TradingStatus(
        instrument_uid=value.instrument_uid, figi=value.figi,
        ticker=value.ticker, class_code=value.class_code,
        trading_status=int(value.trading_status),
        limit_order_available=value.limit_order_available_flag,
        market_order_available=value.market_order_available_flag,
        api_trade_available=value.api_trade_available_flag,
        bestprice_order_available=value.bestprice_order_available_flag,
        only_best_price=value.only_best_price,
    )
