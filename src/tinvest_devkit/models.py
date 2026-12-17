from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Account:
    account_id: str
    name: str
    account_type: int
    status: int


@dataclass(frozen=True)
class Trade:
    trade_id: str
    timestamp: datetime
    quantity: Decimal
    price: Decimal
    currency: str


@dataclass(frozen=True)
class Operation:
    cursor: str
    operation_id: str
    timestamp: datetime
    operation_type: int
    state: int
    name: str
    description: str
    instrument_uid: str | None
    figi: str | None
    quantity: Decimal
    quantity_done: Decimal
    payment: Decimal
    payment_currency: str
    price: Decimal
    price_currency: str
    commission: Decimal
    commission_currency: str
    trades: tuple[Trade, ...]


@dataclass(frozen=True)
class LastPrice:
    instrument_uid: str
    figi: str
    price: Decimal
    timestamp: datetime
    price_type: int


@dataclass(frozen=True)
class InstrumentCandidate:
    """Search metadata from FindInstrument; not a full instrument card."""

    uid: str
    ticker: str
    figi: str | None
    class_code: str
    instrument_type: str
    name: str
    lot: int
    api_trade_available: bool
    position_uid: str | None = None


@dataclass(frozen=True)
class Instrument:
    """Application-owned identity and trading metadata for one instrument."""

    uid: str
    ticker: str
    figi: str | None
    class_code: str
    instrument_type: str
    name: str
    lot: int
    currency: str
    min_price_increment: Decimal
    api_trade_available: bool
    position_uid: str | None = None
    exchange: str | None = None
    asset_uid: str | None = None


@dataclass(frozen=True)
class SecurityPosition:
    instrument_uid: str
    ticker: str
    figi: str
    balance: Decimal
    blocked: Decimal
    instrument_type: str
    position_uid: str | None = None
    class_code: str | None = None
    exchange_blocked: bool | None = None


@dataclass(frozen=True)
class FuturesPosition:
    instrument_uid: str
    position_uid: str | None
    figi: str | None
    ticker: str
    class_code: str | None
    balance: Decimal
    blocked: Decimal


@dataclass(frozen=True)
class OptionsPosition:
    instrument_uid: str
    position_uid: str | None
    ticker: str
    class_code: str | None
    balance: Decimal
    blocked: Decimal


@dataclass(frozen=True)
class MoneyPosition:
    currency: str
    amount: Decimal


@dataclass(frozen=True)
class WithdrawLimitsSnapshot:
    """Broker-reported amounts; account ID is request context, not echoed identity."""

    requested_account_id: str
    money: tuple[MoneyPosition, ...]
    blocked: tuple[MoneyPosition, ...]
    blocked_guarantee: tuple[MoneyPosition, ...]


@dataclass(frozen=True)
class PositionsSnapshot:
    account_id: str
    money: tuple[MoneyPosition, ...]
    blocked_money: tuple[MoneyPosition, ...]
    securities: tuple[SecurityPosition, ...]
    limits_loading_in_progress: bool
    futures: tuple[FuturesPosition, ...] = ()
    options: tuple[OptionsPosition, ...] = ()


@dataclass(frozen=True)
class PortfolioPosition:
    instrument_uid: str
    position_uid: str
    ticker: str
    figi: str
    instrument_type: str
    quantity: Decimal
    quantity_lots: Decimal
    blocked: bool
    blocked_lots: Decimal
    average_position_price: Decimal
    average_position_price_currency: str
    average_position_price_fifo: Decimal
    average_position_price_fifo_currency: str
    current_price: Decimal
    current_price_currency: str
    expected_yield: Decimal
    expected_yield_fifo: Decimal
    daily_yield: Decimal
    daily_yield_currency: str
    class_code: str | None = None
    current_nkd: MoneyPosition | None = None
    average_position_price_pt: Decimal | None = None
    var_margin: MoneyPosition | None = None
    var_margin_settled: MoneyPosition | None = None
    missing_message_fields: tuple[str, ...] | None = None


@dataclass(frozen=True)
class VirtualPortfolioPosition:
    """Broker-reported virtual position; not a physical holding."""

    position_uid: str
    instrument_uid: str
    figi: str
    instrument_type: str
    ticker: str
    class_code: str | None
    quantity: Decimal
    average_position_price: MoneyPosition
    expected_yield: Decimal
    expected_yield_fifo: Decimal
    expire_date: datetime | None
    current_price: MoneyPosition
    average_position_price_fifo: MoneyPosition
    daily_yield: MoneyPosition
    missing_message_fields: tuple[str, ...] | None = None


@dataclass(frozen=True)
class PortfolioSnapshot:
    account_id: str
    total_amount_shares: Decimal
    total_amount_bonds: Decimal
    total_amount_etf: Decimal
    total_amount_currencies: Decimal
    total_amount_futures: Decimal
    total_amount_options: Decimal
    total_amount_sp: Decimal
    total_amount_dfa: Decimal
    total_amount_portfolio: Decimal
    currency: str
    expected_yield: Decimal
    daily_yield: Decimal
    daily_yield_currency: str
    daily_yield_relative: Decimal
    positions: tuple[PortfolioPosition, ...]
    virtual_positions: tuple[VirtualPortfolioPosition, ...] = ()
    missing_message_fields: tuple[str, ...] | None = None

@dataclass(frozen=True)
class HistoricCandle:
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    is_complete: bool
    candle_source: int
    volume_buy: int
    volume_sell: int


@dataclass(frozen=True)
class OrderBookLevel:
    """Broker quotation per instrument, volume in lots, not cash value."""

    price: Decimal
    quantity_lots: int


@dataclass(frozen=True)
class OrderBookSnapshot:
    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    depth: int
    bids: tuple[OrderBookLevel, ...]
    asks: tuple[OrderBookLevel, ...]
    last_price: Decimal
    close_price: Decimal
    limit_up: Decimal
    limit_down: Decimal
    last_price_timestamp: datetime
    close_price_timestamp: datetime
    timestamp: datetime


@dataclass(frozen=True)
class TradingStatus:
    """Broker instrument capabilities, not account authorization."""

    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    trading_status: int
    limit_order_available: bool
    market_order_available: bool
    api_trade_available: bool
    bestprice_order_available: bool
    only_best_price: bool
