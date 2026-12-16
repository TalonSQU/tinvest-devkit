from datetime import datetime, timezone
from decimal import Decimal, Inexact, Rounded, localcontext

import pytest

from t_tech.invest import (
    HistoricCandle as SdkHistoricCandle,
    LastPrice as SdkLastPrice,
    MoneyValue,
    PortfolioPosition as SdkPortfolioPosition,
    PortfolioResponse,
    PositionsResponse,
    PositionsSecurities,
    Quotation,
)

from tinvest_devkit.mapper import (
    map_historic_candle,
    map_last_price,
    map_portfolio_response,
    map_positions_response,
    money_value_to_decimal,
    quotation_to_decimal,
)


def test_money_value_to_decimal() -> None:
    value = MoneyValue(
        currency="rub",
        units=163,
        nano=50_000_000,
    )

    assert (
        money_value_to_decimal(value)
        == Decimal("163.05")
    )


def test_negative_money_value_to_decimal() -> None:
    value = MoneyValue(
        currency="rub",
        units=-326,
        nano=-100_000_000,
    )

    assert (
        money_value_to_decimal(value)
        == Decimal("-326.1")
    )


def test_quotation_to_decimal() -> None:
    value = Quotation(
        units=1,
        nano=250_000_000,
    )

    assert (
        quotation_to_decimal(value)
        == Decimal("1.25")
    )


def test_map_last_price() -> None:
    timestamp = datetime(
        2026,
        8,
        24,
        10,
        0,
        tzinfo=timezone.utc,
    )

    value = SdkLastPrice(
        figi="TESTFIGI",
        price=Quotation(
            units=100,
            nano=500_000_000,
        ),
        time=timestamp,
        instrument_uid="instrument-1",
        last_price_type=1,
    )

    result = map_last_price(value)

    assert result.instrument_uid == "instrument-1"
    assert result.figi == "TESTFIGI"
    assert result.price == Decimal("100.5")
    assert result.timestamp == timestamp
    assert result.price_type == 1

def test_map_positions_response() -> None:
    response = PositionsResponse(
        money=[
            MoneyValue(
                currency="rub",
                units=125,
                nano=500_000_000,
            )
        ],
        blocked=[
            MoneyValue(
                currency="rub",
                units=10,
                nano=0,
            )
        ],
        securities=[
            PositionsSecurities(
                figi="TESTFIGI",
                blocked=1,
                balance=43,
                position_uid="position-1",
                instrument_uid="instrument-1",
                exchange_blocked=False,
                instrument_type="etf",
                ticker="TEST",
            )
        ],
        limits_loading_in_progress=False,
        futures=[],
        options=[],
        account_id="account-1",
    )

    result = map_positions_response(
        response
    )

    assert result.account_id == "account-1"
    assert result.money[0].currency == "rub"
    assert (
        result.money[0].amount
        == Decimal("125.5")
    )
    assert (
        result.blocked_money[0].amount
        == Decimal("10")
    )
    assert result.securities[0].ticker == "TEST"
    assert result.securities[0].class_code is None
    assert result.securities[0].position_uid == "position-1"
    assert (
        result.securities[0].balance
        == Decimal("43")
    )


def test_map_portfolio_response() -> None:
    position = SdkPortfolioPosition(
        figi="TESTFIGI",
        instrument_type="etf",
        quantity=Quotation(
            units=43,
            nano=0,
        ),
        average_position_price=MoneyValue(
            currency="rub",
            units=161,
            nano=120_000_000,
        ),
        expected_yield=Quotation(
            units=83,
            nano=80_000_000,
        ),
        current_price=MoneyValue(
            currency="rub",
            units=163,
            nano=50_000_000,
        ),
        average_position_price_fifo=MoneyValue(
            currency="rub",
            units=161,
            nano=120_000_000,
        ),
        quantity_lots=Quotation(
            units=43,
            nano=0,
        ),
        blocked=False,
        blocked_lots=Quotation(
            units=0,
            nano=0,
        ),
        position_uid="position-1",
        instrument_uid="instrument-1",
        expected_yield_fifo=Quotation(
            units=83,
            nano=80_000_000,
        ),
        daily_yield=MoneyValue(
            currency="rub",
            units=1,
            nano=290_000_000,
        ),
        ticker="TEST",
    )

    zero = MoneyValue(
        currency="rub",
        units=0,
        nano=0,
    )

    response = PortfolioResponse(
        total_amount_shares=zero,
        total_amount_bonds=zero,
        total_amount_etf=MoneyValue(
            currency="rub",
            units=7011,
            nano=150_000_000,
        ),
        total_amount_currencies=MoneyValue(
            currency="rub",
            units=71,
            nano=930_000_000,
        ),
        total_amount_futures=zero,
        expected_yield=Quotation(
            units=1,
            nano=180_000_000,
        ),
        positions=[position],
        account_id="account-1",
        total_amount_options=zero,
        total_amount_sp=zero,
        total_amount_portfolio=MoneyValue(
            currency="rub",
            units=7083,
            nano=80_000_000,
        ),
        virtual_positions=[],
        daily_yield=MoneyValue(
            currency="rub",
            units=1,
            nano=290_000_000,
        ),
        daily_yield_relative=Quotation(
            units=0,
            nano=20_000_000,
        ),
        total_amount_dfa=zero,
    )

    result = map_portfolio_response(
        response
    )

    assert result.account_id == "account-1"
    assert (
        result.total_amount_portfolio
        == Decimal("7083.08")
    )
    assert result.currency == "rub"
    assert result.expected_yield == Decimal("1.18")
    assert len(result.positions) == 1
    assert (
        result.positions[0].quantity
        == Decimal("43")
    )
    assert (
        result.positions[0].current_price
        == Decimal("163.05")
    )

def test_map_historic_candle() -> None:
    timestamp = datetime(
        2026,
        8,
        24,
        10,
        0,
        tzinfo=timezone.utc,
    )

    value = SdkHistoricCandle(
        open=Quotation(
            units=100,
            nano=0,
        ),
        high=Quotation(
            units=110,
            nano=0,
        ),
        low=Quotation(
            units=95,
            nano=0,
        ),
        close=Quotation(
            units=105,
            nano=500_000_000,
        ),
        volume=12345,
        time=timestamp,
        is_complete=True,
        candle_source=1,
        volume_buy=7000,
        volume_sell=5345,
    )

    result = map_historic_candle(
        value
    )

    assert result.timestamp == timestamp
    assert result.open == Decimal("100")
    assert result.high == Decimal("110")
    assert result.low == Decimal("95")
    assert result.close == Decimal("105.5")
    assert result.volume == 12345
    assert result.is_complete is True
    assert result.candle_source == 1
    assert result.volume_buy == 7000
    assert result.volume_sell == 5345


def test_positions_mapper_uses_generated_wire_contract():
    from t_tech.invest import _grpc_helpers
    from t_tech.invest.grpc import operations, operations_pb2

    wire = operations_pb2.PositionsResponse(account_id="synthetic", limits_loading_in_progress=True)
    wire.securities.add(instrument_uid="s", position_uid="sp", class_code="TQBR", exchange_blocked=True)
    wire.futures.add(instrument_uid="f", position_uid="fp", class_code="FUT", balance=-5)
    wire.options.add(instrument_uid="o", position_uid="op", class_code="OPT", balance=-3)
    response = _grpc_helpers.protobuf_to_dataclass(wire, operations.PositionsResponse)
    result = map_positions_response(response)
    assert result.securities[0].class_code == "TQBR" and result.securities[0].exchange_blocked
    assert result.futures[0].class_code == "FUT" and result.futures[0].balance == Decimal(-5)
    assert result.options[0].class_code == "OPT" and result.options[0].balance == Decimal(-3)
    assert result.limits_loading_in_progress


@pytest.mark.parametrize(
    "units,nano,expected",
    [
        (2**63 - 1, 999_999_999, "9223372036854775807.999999999"),
        (-2**63, -999_999_999, "-9223372036854775808.999999999"),
        (0, -1, "-1E-9"),
        (0, 1, "1E-9"),
        (0, 0, "0"),
        (1, 250_000_000, "1.25"),
        (-326, -100_000_000, "-326.1"),
        (42, 0, "42"),
    ],
)
def test_sdk_decimal_conversion_is_context_independent(
    units: int, nano: int, expected: str,
) -> None:
    quotation = Quotation(units=units, nano=nano)
    money = MoneyValue(currency="rub", units=units, nano=nano)
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.Emax = 2
        ctx.Emin = -2
        ctx.traps[Inexact] = True
        ctx.traps[Rounded] = True
        ctx.clear_flags()
        for result in (quotation_to_decimal(quotation), money_value_to_decimal(money)):
            assert result == Decimal(expected)
            assert str(result) == expected
        assert not any(ctx.flags.values())
        assert ctx.prec == 2 and ctx.Emax == 2 and ctx.Emin == -2
