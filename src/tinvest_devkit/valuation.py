"""Offline quotation estimates with explicit units; never broker execution prices.

The input parameters must refer to the same instrument and suitable observation
times. No network, fees, account margin, settlement rounding, or FX discovery.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Context, Decimal, Inexact, ROUND_HALF_EVEN, localcontext
from fractions import Fraction

from tinvest_devkit.instrument_cards import ReferenceMoney


@dataclass(frozen=True)
class MoneyEstimate:
    amount: Decimal
    currency: str
    inexact: bool


@dataclass(frozen=True)
class BondEstimate:
    clean: MoneyEstimate
    accrued: MoneyEstimate | None
    dirty: MoneyEstimate | None


def _currency(value: str) -> str:
    if (not isinstance(value, str) or len(value) != 3
            or not value.isascii() or not value.isalpha()):
        raise ValueError("explicit three-letter currency required")
    return value.lower()


def _decimal(value: Decimal, name: str, *, positive: bool = False) -> Fraction:
    # Bound conversion before creating potentially very large integers.
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    parts = value.as_tuple()
    if len(parts.digits) > 38 or not -18 <= parts.exponent <= 18:
        raise ValueError(f"{name} exceeds local decimal bounds")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive")
    return Fraction(value)


def _count(value: int, name: str) -> int:
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValueError(f"{name} must be a positive signed-int64 integer")
    return value


def _estimate(value: Fraction, currency: str) -> MoneyEstimate:
    # Exact rational intermediates, one deterministic conversion to Decimal.
    # Do not inherit caller precision, rounding or traps.
    with localcontext(Context(prec=50, rounding=ROUND_HALF_EVEN)) as ctx:
        amount = Decimal(value.numerator) / Decimal(value.denominator)
        return MoneyEstimate(amount, currency, bool(ctx.flags[Inexact]))


def estimate_share_or_etf(
    *, price_per_unit: Decimal, settlement_currency: str, lot_size: int, lots: int,
) -> MoneyEstimate:
    """Cash quotation per security multiplied by number of securities."""
    return _estimate(
        _decimal(price_per_unit, "price_per_unit", positive=True)
        * _count(lot_size, "lot_size") * _count(lots, "lots"),
        _currency(settlement_currency),
    )


def estimate_currency(
    *, price_per_nominal: Decimal, nominal_units: Decimal,
    settlement_currency: str, lot_size: int, lots: int,
) -> MoneyEstimate:
    """Cash quotation per nominal currency units, e.g. per 100 JPY."""
    return _estimate(
        _decimal(price_per_nominal, "price_per_nominal", positive=True)
        / _decimal(nominal_units, "nominal_units", positive=True)
        * _count(lot_size, "lot_size") * _count(lots, "lots"),
        _currency(settlement_currency),
    )


def estimate_bond(
    *, price_percent: Decimal, nominal_per_security: ReferenceMoney,
    settlement_currency: str, lot_size: int, lots: int,
    settlement_per_nominal_currency: Decimal | None = None,
    accrued_per_lot: ReferenceMoney | None = None,
) -> BondEstimate:
    """Clean estimate plus optional explicitly per-lot accrued interest.

    FX orientation: settlement currency units per one unit of nominal currency.
    Unknown accrued interest means dirty estimate is unavailable, not zero.
    The caller must establish the per-lot basis and currency of accrued interest.
    """
    settlement = _currency(settlement_currency)
    nominal_currency = _currency(nominal_per_security.currency)
    nominal = _decimal(nominal_per_security.value, "nominal_per_security", positive=True)
    quantity = _count(lot_size, "lot_size") * _count(lots, "lots")
    clean = _decimal(price_percent, "price_percent", positive=True) / 100 * nominal * quantity
    if nominal_currency == settlement:
        if settlement_per_nominal_currency is not None:
            raise ValueError("FX rate is not needed for matching currencies")
    else:
        if settlement_per_nominal_currency is None:
            raise ValueError("explicit FX rate required for different currencies")
        clean *= _decimal(settlement_per_nominal_currency, "FX rate", positive=True)
    clean_estimate = _estimate(clean, settlement)
    if accrued_per_lot is None:
        return BondEstimate(clean_estimate, None, None)
    if _currency(accrued_per_lot.currency) != settlement:
        raise ValueError("accrued interest must use settlement currency")
    accrued = _decimal(accrued_per_lot.value, "accrued_per_lot") * lots
    if accrued < 0:
        raise ValueError("accrued interest must be nonnegative")
    return BondEstimate(clean_estimate, _estimate(accrued, settlement),
                        _estimate(clean + accrued, settlement))


def estimate_futures_notional(
    *, price_points: Decimal, min_price_increment: Decimal,
    tick_value_per_contract: ReferenceMoney, contracts: int,
) -> MoneyEstimate:
    """Point quotation converted to notional, not collateral or cash flow."""
    return _estimate(
        _decimal(price_points, "price_points")
        / _decimal(min_price_increment, "min_price_increment", positive=True)
        * _decimal(tick_value_per_contract.value, "tick_value", positive=True)
        * _count(contracts, "contracts"),
        _currency(tick_value_per_contract.currency),
    )
