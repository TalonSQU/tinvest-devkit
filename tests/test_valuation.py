from decimal import Decimal, Inexact, localcontext

import pytest

from tinvest_devkit.instrument_cards import ReferenceMoney
from tinvest_devkit.valuation import (
    estimate_bond, estimate_currency, estimate_futures_notional, estimate_share_or_etf,
)

D = Decimal


def money(value, currency="rub"):
    return ReferenceMoney(D(value), currency)


def test_share_and_currency_lots():
    share = estimate_share_or_etf(price_per_unit=D("12.345678901"),
                                 settlement_currency="RUB", lot_size=10, lots=2)
    assert share.amount == D("246.913578020")
    assert share.currency == "rub" and not share.inexact
    fx = estimate_currency(price_per_nominal=D("60.25"), nominal_units=D(100),
                           settlement_currency="rub", lot_size=1000, lots=3)
    assert fx.amount == D("1807.5") and not fx.inexact


def test_bond_accrual_is_per_lot_not_per_security():
    common = dict(price_percent=D("98.5"), nominal_per_security=money("1000"),
                  settlement_currency="rub", lot_size=2, lots=3)
    result = estimate_bond(**common, accrued_per_lot=money("11.25"))
    assert result.clean.amount == D("5910")
    assert result.accrued.amount == D("33.75")
    assert result.dirty.amount == D("5943.75")
    unknown = estimate_bond(**common)
    assert unknown.accrued is unknown.dirty is None
    assert estimate_bond(**common, accrued_per_lot=money("0")).dirty.amount == result.clean.amount


def test_bond_currency_conversion_requires_explicit_rate():
    common = dict(price_percent=D("97.5"), nominal_per_security=money("1000", "usd"),
                  settlement_currency="rub", lot_size=1, lots=2)
    with pytest.raises(ValueError, match="FX"):
        estimate_bond(**common)
    result = estimate_bond(**common, settlement_per_nominal_currency=D("90"),
                           accrued_per_lot=money("5"))
    assert result.clean.amount == D("175500") and result.dirty.amount == D("175510")
    with pytest.raises(ValueError, match="settlement currency"):
        estimate_bond(**common, settlement_per_nominal_currency=D("90"),
                      accrued_per_lot=money("5", "usd"))


def test_futures_notional_is_not_margin_and_can_be_negative():
    common = dict(min_price_increment=D("0.25"), tick_value_per_contract=money("12.5"),
                  contracts=2)
    assert estimate_futures_notional(price_points=D("100"), **common).amount == D(10000)
    assert estimate_futures_notional(price_points=D("-2"), **common).amount == D(-200)
    assert estimate_futures_notional(price_points=D(0), **common).amount == D(0)


def test_deterministic_precision_and_inexact_flag():
    def calculate():
        return estimate_currency(price_per_nominal=D(1), nominal_units=D(3),
                                 settlement_currency="rub", lot_size=1, lots=1)
    expected = calculate()
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        assert calculate() == expected
    assert expected.inexact
    assert expected.amount == D("0." + "3" * 50)


@pytest.mark.parametrize("price", [1, 1.0, True, D("NaN"), D("Infinity"),
                                   D(0), D(-1), D("1e1000000"), D("1e-1000000")])
def test_bad_share_price(price):
    with pytest.raises(ValueError):
        estimate_share_or_etf(price_per_unit=price, settlement_currency="rub",
                              lot_size=1, lots=1)


@pytest.mark.parametrize("lots", [0, -1, True, 1.0, 2**63])
def test_bad_lot_count(lots):
    with pytest.raises(ValueError):
        estimate_share_or_etf(price_per_unit=D(1), settlement_currency="rub",
                              lot_size=1, lots=lots)


@pytest.mark.parametrize("currency", ["", "ruble", "12a", "руб"])
def test_bad_currency(currency):
    with pytest.raises(ValueError):
        estimate_share_or_etf(price_per_unit=D(1), settlement_currency=currency,
                              lot_size=1, lots=1)


def test_invalid_divisors_and_bond_context():
    for value in (D(0), D(-1)):
        with pytest.raises(ValueError):
            estimate_currency(price_per_nominal=D(1), nominal_units=value,
                              settlement_currency="rub", lot_size=1, lots=1)
        with pytest.raises(ValueError):
            estimate_futures_notional(price_points=D(1), min_price_increment=value,
                                       tick_value_per_contract=money("1"), contracts=1)
    common = dict(price_percent=D(100), nominal_per_security=money("1000"),
                  settlement_currency="rub", lot_size=1, lots=1)
    with pytest.raises(ValueError, match="not needed"):
        estimate_bond(**common, settlement_per_nominal_currency=D(1))
    with pytest.raises(ValueError, match="nonnegative"):
        estimate_bond(**common, accrued_per_lot=money("-1"))
