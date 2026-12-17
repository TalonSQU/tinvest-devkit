"""Read-only asset directory and option chain models for the pinned SDK."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import IntEnum

from tinvest_devkit.mapper import money_value_to_decimal, quotation_to_decimal


class CatalogScope(IntEnum):
    BASE = 1
    ALL = 2


class CatalogKind(IntEnum):
    BOND = 1
    SHARE = 2
    CURRENCY = 3
    ETF = 4
    FUTURES = 5
    STRUCTURED_NOTE = 6
    OPTION = 7
    CLEARING_CERTIFICATE = 8
    INDEX = 9
    COMMODITY = 10
    DFA = 11


@dataclass(frozen=True)
class InstrumentLink:
    link_type: str
    instrument_uid: str


@dataclass(frozen=True)
class CatalogInstrument:
    uid: str
    position_uid: str | None
    figi: str | None
    ticker: str
    class_code: str
    instrument_type: str
    instrument_kind: int
    links: tuple[InstrumentLink, ...]


@dataclass(frozen=True)
class CatalogAsset:
    uid: str
    asset_type: int
    name: str
    instruments: tuple[CatalogInstrument, ...]


@dataclass(frozen=True)
class ClearingCertificate:
    """Reference nominal, not collateral value or permission to trade."""

    asset_uid: str
    name: str
    isin: str | None
    nominal: Decimal
    nominal_currency: str
    instruments: tuple[CatalogInstrument, ...]


@dataclass(frozen=True)
class AssetCatalog:
    """A broker response with requested filters, not a coverage guarantee."""

    scope: CatalogScope
    kind: CatalogKind | None
    assets: tuple[CatalogAsset, ...]


@dataclass(frozen=True)
class OptionContract:
    uid: str
    position_uid: str | None
    ticker: str
    class_code: str
    name: str
    currency: str
    settlement_currency: str
    lot: int
    min_price_increment: Decimal
    basic_asset_position_uid: str | None
    basic_asset: str
    basic_asset_size: Decimal
    strike_price: Decimal
    strike_currency: str
    direction: int
    payment_type: int
    style: int
    settlement_type: int
    expiration: datetime
    trading_status: int
    api_trade_available: bool
    buy_available: bool
    sell_available: bool
    for_qual_investor: bool


@dataclass(frozen=True)
class OptionChain:
    requested_asset_uid: str
    options: tuple[OptionContract, ...]


def require_uid(value, label):
    if (not isinstance(value, str) or not value
            or any(char.isspace() for char in value)):
        raise ValueError(f"{label} is required")
    return value


def _unique(values, label):
    seen = set()
    for value in values:
        if value.uid in seen:
            raise ValueError(f"duplicate {label} UID")
        seen.add(value.uid)
    return values


def _map_instrument(value):
    return CatalogInstrument(
        uid=require_uid(value.uid, "instrument_uid"), position_uid=value.position_uid or None,
        figi=value.figi or None, ticker=value.ticker, class_code=value.class_code,
        instrument_type=value.instrument_type, instrument_kind=int(value.instrument_kind),
        links=tuple(InstrumentLink(link.type, require_uid(link.instrument_uid, "linked instrument_uid"))
                    for link in value.links),
    )


def map_asset_catalog(response, scope, kind):
    assets = tuple(CatalogAsset(
        uid=require_uid(asset.uid, "asset_uid"), asset_type=int(asset.type), name=asset.name,
        instruments=_unique(tuple(_map_instrument(row) for row in asset.instruments), "instrument"),
    ) for asset in response.assets)
    # An instrument can be referenced by multiple asset groups; do not silently
    # deduplicate or require linked targets to belong to this filtered response.
    return AssetCatalog(scope, kind, _unique(assets, "asset"))


def map_clearing_certificate(response, asset_uid: str) -> ClearingCertificate:
    # Preserve wire presence: the generated SDK dataclass collapses an absent
    # non-optional Quotation to zero.
    asset = response.asset
    if not response.HasField("asset") or asset.uid != asset_uid:
        raise ValueError("unexpected clearing certificate asset UID")
    if asset.type != 4 or asset.WhichOneof("ext") != "security":
        raise ValueError("asset is not a clearing certificate")
    security = asset.security
    if (security.type != "clearing_certificate"
            or security.WhichOneof("ext") != "clearing_certificate"):
        raise ValueError("asset is not a clearing certificate")
    certificate = security.clearing_certificate
    if not certificate.HasField("nominal") or not certificate.nominal_currency.strip():
        raise ValueError("missing clearing certificate nominal or currency")
    return ClearingCertificate(
        asset_uid=asset.uid, name=asset.name, isin=security.isin or None,
        nominal=quotation_to_decimal(certificate.nominal),
        nominal_currency=certificate.nominal_currency,
        instruments=_unique(tuple(_map_instrument(row) for row in asset.instruments), "instrument"),
    )


def map_option(value) -> OptionContract:
    return OptionContract(
        uid=require_uid(value.uid, "option_uid"), position_uid=value.position_uid or None,
        ticker=value.ticker, class_code=value.class_code, name=value.name,
        currency=value.currency, settlement_currency=value.settlement_currency, lot=value.lot,
        min_price_increment=quotation_to_decimal(value.min_price_increment),
        basic_asset_position_uid=value.basic_asset_position_uid or None, basic_asset=value.basic_asset,
        basic_asset_size=quotation_to_decimal(value.basic_asset_size),
        strike_price=money_value_to_decimal(value.strike_price), strike_currency=value.strike_price.currency,
        direction=int(value.direction), payment_type=int(value.payment_type), style=int(value.style),
        settlement_type=int(value.settlement_type), expiration=value.expiration_date,
        trading_status=int(value.trading_status), api_trade_available=value.api_trade_available_flag,
        buy_available=value.buy_available_flag, sell_available=value.sell_available_flag,
        for_qual_investor=value.for_qual_investor_flag,
    )


def map_option_chain(response, asset_uid, expected_position_uid=None):
    rows = tuple(map_option(value) for value in response.instruments)
    if expected_position_uid is not None and any(
            row.basic_asset_position_uid != expected_position_uid for row in rows):
        raise ValueError("option underlying position UID differs from expected")
    return OptionChain(asset_uid, _unique(rows, "option"))
