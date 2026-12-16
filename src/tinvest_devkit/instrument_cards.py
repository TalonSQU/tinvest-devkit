"""Read-only specialized bond and currency cards; raw reference values."""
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


def _reference(value, uid: str) -> InstrumentReference:
    if value.uid != uid:
        raise ValueError("specialized card returned a different instrument UID")
    return InstrumentReference(
        uid, value.figi or None, value.ticker, value.class_code, value.name,
        value.lot, value.currency, quotation_to_decimal(value.min_price_increment),
        value.exchange, value.position_uid or None, value.asset_uid or None,
        int(value.trading_status), value.api_trade_available_flag,
        value.buy_available_flag, value.sell_available_flag, value.for_qual_investor_flag,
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
