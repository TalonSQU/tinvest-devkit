"""Read-only specialized instrument cards; raw reference values."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True)
class ReferenceMoney:
    value: Decimal
    currency: str


@dataclass(frozen=True)
class InstrumentReference:
    uid: str
    figi: str | None
    ticker: str
    class_code: str
    name: str
    lot: int
    settlement_currency: str
    min_price_increment: Decimal
    exchange: str
    position_uid: str | None
    asset_uid: str | None
    trading_status: int
    api_trade_available: bool
    buy_available: bool
    sell_available: bool
    for_qual_investor: bool
    real_exchange: int | None = None
    required_tests: tuple[str, ...] = ()
    short_enabled: bool | None = None
    for_iis: bool | None = None
    blocked_tca: bool | None = None
    first_minute_candle_date: datetime | None = None
    first_daily_candle_date: datetime | None = None


@dataclass(frozen=True)
class BondCard:
    reference: InstrumentReference
    isin: str
    nominal: ReferenceMoney
    initial_nominal: ReferenceMoney
    aci_value: ReferenceMoney
    maturity_date: datetime | None
    call_date: datetime | None
    coupon_quantity_per_year: int
    floating_coupon: bool
    perpetual: bool
    amortization: bool
    subordinated: bool
    bond_type: int


@dataclass(frozen=True)
class CurrencyCard:
    reference: InstrumentReference
    iso_currency_name: str
    nominal: ReferenceMoney


@dataclass(frozen=True)
class ShareCard:
    reference: InstrumentReference
    isin: str
    nominal: ReferenceMoney
    share_type: int
    ipo_date: datetime | None
    issue_size: int
    issue_size_plan: int
    country_of_risk: str
    sector: str
    div_yield_flag: bool
    liquidity_flag: bool
    instrument_exchange: int


@dataclass(frozen=True)
class EtfCard:
    reference: InstrumentReference
    isin: str
    fixed_commission: Decimal
    focus_type: str
    released_date: datetime | None
    num_shares: Decimal
    country_of_risk: str
    sector: str
    rebalancing_freq: str
    liquidity_flag: bool
    instrument_exchange: int


@dataclass(frozen=True)
class FutureCard:
    reference: InstrumentReference
    futures_type: str
    asset_type: str
    basic_asset: str
    basic_asset_position_uid: str | None
    basic_asset_size: Decimal
    first_trade_date: datetime | None
    last_trade_date: datetime | None
    expiration_date: datetime | None
    country_of_risk: str
    sector: str
    initial_margin_on_buy: ReferenceMoney
    initial_margin_on_sell: ReferenceMoney
    min_price_increment_amount: Decimal


def _reference(value, uid: str, *, has_asset_uid: bool = True,
               has_blocked_tca: bool = True) -> InstrumentReference:
    if value.uid != uid:
        raise ValueError("specialized card returned a different instrument UID")
    return InstrumentReference(
        uid, value.figi or None, value.ticker, value.class_code, value.name,
        value.lot, value.currency, quotation_to_decimal(value.min_price_increment),
        value.exchange, value.position_uid or None,
        (value.asset_uid or None) if has_asset_uid else None,
        int(value.trading_status), value.api_trade_available_flag,
        value.buy_available_flag, value.sell_available_flag, value.for_qual_investor_flag,
        int(value.real_exchange), tuple(value.required_tests),
        value.short_enabled_flag, value.for_iis_flag,
        value.blocked_tca_flag if has_blocked_tca else None,
        _date(value.first_1min_candle_date), _date(value.first_1day_candle_date),
    )


def _money(value) -> ReferenceMoney:
    return ReferenceMoney(money_value_to_decimal(value), value.currency)


def _date(value: datetime) -> datetime | None:
    # Epoch is unusable as a contemporary bond maturity/call date.
    return None if value == _EPOCH else value


def map_bond(value, uid: str) -> BondCard:
    return BondCard(
        _reference(value, uid), value.isin, _money(value.nominal),
        _money(value.initial_nominal), _money(value.aci_value),
        _date(value.maturity_date), _date(value.call_date),
        value.coupon_quantity_per_year, value.floating_coupon_flag,
        value.perpetual_flag, value.amortization_flag, value.subordinated_flag,
        int(value.bond_type),
    )


def map_currency(value, uid: str) -> CurrencyCard:
    return CurrencyCard(_reference(value, uid), value.iso_currency_name, _money(value.nominal))


def map_share(value, uid: str) -> ShareCard:
    return ShareCard(
        _reference(value, uid), value.isin, _money(value.nominal),
        int(value.share_type), _date(value.ipo_date), value.issue_size,
        value.issue_size_plan, value.country_of_risk, value.sector,
        value.div_yield_flag, value.liquidity_flag, int(value.instrument_exchange),
    )


def map_etf(value, uid: str) -> EtfCard:
    return EtfCard(
        _reference(value, uid), value.isin, quotation_to_decimal(value.fixed_commission),
        value.focus_type, _date(value.released_date), quotation_to_decimal(value.num_shares),
        value.country_of_risk, value.sector, value.rebalancing_freq,
        value.liquidity_flag, int(value.instrument_exchange),
    )


def map_future(value, uid: str) -> FutureCard:
    return FutureCard(
        _reference(value, uid, has_asset_uid=False), value.futures_type,
        value.asset_type, value.basic_asset, value.basic_asset_position_uid or None,
        quotation_to_decimal(value.basic_asset_size), _date(value.first_trade_date),
        _date(value.last_trade_date), _date(value.expiration_date), value.country_of_risk,
        value.sector, _money(value.initial_margin_on_buy), _money(value.initial_margin_on_sell),
        quotation_to_decimal(value.min_price_increment_amount),
    )


@dataclass(frozen=True)
class OrderTypeFlags:
    limit: bool
    market: bool
    bestprice: bool


@dataclass(frozen=True)
class StructuredUnderlying:
    asset_uid: str
    asset_type: int
    initial_price: Decimal


@dataclass(frozen=True)
class StructuredYield:
    yield_type: int
    value: Decimal


@dataclass(frozen=True)
class StructuredNoteCard:
    reference: InstrumentReference
    isin: str
    nominal: ReferenceMoney
    maturity_date: datetime | None
    placement_date: datetime | None
    issue_kind: str
    issue_size: int
    issue_size_plan: int
    order_types: OrderTypeFlags
    pawnshop_list_flag: bool
    liquidity_flag: bool
    borrow_name: str
    note_type: str
    logic_portfolio: int
    asset_type: int
    basic_assets: tuple[StructuredUnderlying, ...]
    safety_barrier: Decimal
    coupon_period_base: str
    observation_principle: int
    observation_frequency: str
    initial_price_fixing_date: datetime | None
    yields: tuple[StructuredYield, ...]
    coupon_saving: bool
    sector: str
    country_of_risk: str


@dataclass(frozen=True)
class DfaCard:
    """Pinned DfaResponse has no FIGI, class code or trading-status field."""

    uid: str
    ticker: str
    name: str
    position_uid: str | None
    min_price_increment: Decimal
    lot: int
    nominal: ReferenceMoney
    currency: str
    maturity_date: datetime | None
    short_enabled: bool
    api_trade_available: bool
    buy_available: bool
    sell_available: bool
    order_types: OrderTypeFlags
    for_iis: bool
    for_qual_investor: bool
    dfa_type: str
    basic_asset_uids: tuple[str, ...]
    forecast_yield_min: Decimal
    forecast_yield_max: Decimal
    yield_to_maturity: Decimal
    coupon_value: Decimal
    coupon_payment_frequency: int
    coupon_payment_date: datetime | None
    aci_value: Decimal


@dataclass(frozen=True)
class IndexConstituent:
    instrument_uid: str
    weight_percent: Decimal


@dataclass(frozen=True)
class IndicativeCard:
    """Reference market series; no lot, tick or API trade flag in pinned schema."""

    uid: str
    figi: str | None
    ticker: str
    class_code: str
    currency: str
    instrument_kind: int
    name: str
    exchange: str
    buy_available: bool
    sell_available: bool
    index_composition: tuple[IndexConstituent, ...]


def _order_types(value) -> OrderTypeFlags:
    return OrderTypeFlags(value.limit_order_available_flag,
                          value.market_order_available_flag, value.bestprice_order_available_flag)


def map_structured_note(value, uid: str) -> StructuredNoteCard:
    from tinvest_devkit.catalog import require_uid

    return StructuredNoteCard(
        _reference(value, uid, has_blocked_tca=False), value.isin, _money(value.nominal),
        _date(value.maturity_date), _date(value.placement_date), value.issue_kind,
        value.issue_size, value.issue_size_plan, _order_types(value),
        value.pawnshop_list_flag, value.liquidity_flag, value.borrow_name,
        value.type, int(value.logic_portfolio), int(value.asset_type),
        tuple(StructuredUnderlying(require_uid(row.uid, "underlying_asset_uid"), int(row.type),
                                   quotation_to_decimal(row.initial_price)) for row in value.basic_assets),
        quotation_to_decimal(value.safety_barrier), value.coupon_period_base,
        int(value.observation_principle), value.observation_frequency,
        _date(value.initial_price_fixing_date),
        tuple(StructuredYield(int(row.type), quotation_to_decimal(row.value)) for row in value.yield_),
        value.coupon_saving_flag, value.sector, value.country_of_risk,
    )


def map_dfa(value, uid: str) -> DfaCard:
    from tinvest_devkit.catalog import require_uid

    if value.uid != uid:
        raise ValueError("digital asset card returned a different instrument UID")
    return DfaCard(
        require_uid(value.uid, "instrument_uid"), value.ticker, value.name, value.position_uid or None,
        quotation_to_decimal(value.min_price_increment), value.lot, _money(value.nominal),
        value.currency, _date(value.maturity_date), value.short_enabled_flag,
        value.api_trade_available_flag, value.buy_available_flag, value.sell_available_flag,
        _order_types(value), value.for_iis_flag, value.for_qual_investor_flag, value.type,
        tuple(require_uid(row.uid, "underlying_asset_uid") for row in value.basic_assets),
        quotation_to_decimal(value.forecast_yield.min_value),
        quotation_to_decimal(value.forecast_yield.max_value),
        quotation_to_decimal(value.yield_to_maturity), quotation_to_decimal(value.coupon_value),
        value.coupon_payment_frequency, _date(value.coupon_payment_date),
        quotation_to_decimal(value.aci_value),
    )


def map_dfas(response) -> tuple[DfaCard, ...]:
    rows = tuple(map_dfa(value, value.uid) for value in response.instruments)
    if len({row.uid for row in rows}) != len(rows):
        raise ValueError("duplicate digital asset UID")
    return rows


def map_indicatives(response) -> tuple[IndicativeCard, ...]:
    from tinvest_devkit.catalog import require_uid

    rows = tuple(IndicativeCard(
        require_uid(value.uid, "indicative_uid"), value.figi or None, value.ticker, value.class_code,
        value.currency, int(value.instrument_kind), value.name, value.exchange,
        value.buy_available_flag, value.sell_available_flag,
        tuple(IndexConstituent(require_uid(row.uid, "constituent_uid"),
                               quotation_to_decimal(row.weight)) for row in value.index_composition),
    ) for value in response.instruments)
    if len({row.uid for row in rows}) != len(rows):
        raise ValueError("duplicate indicative UID")
    return rows
