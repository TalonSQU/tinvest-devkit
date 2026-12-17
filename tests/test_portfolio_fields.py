from datetime import datetime, timezone
from decimal import Decimal

from t_tech.invest import PortfolioPosition as LegacyPosition
from t_tech.invest import _grpc_helpers
from t_tech.invest.grpc import operations, operations_pb2

from tinvest_devkit.mapper import map_portfolio_response, map_portfolio_position
from tinvest_devkit.models import MoneyPosition


def decoded(response):
    wire = operations_pb2.PortfolioResponse.FromString(response.SerializeToString())
    return _grpc_helpers.protobuf_to_dataclass(wire, operations.PortfolioResponse)


def test_portfolio_fields_from_pinned_wire_contract():
    response = operations_pb2.PortfolioResponse(account_id="synthetic-account")
    position = response.positions.add(instrument_uid="physical", position_uid="p",
                                      ticker="FUT", class_code="SPBFUT")
    position.current_nkd.currency = "rub"
    position.current_nkd.nano = 125000001
    position.average_position_price_pt.units = 123
    position.average_position_price_pt.nano = 500000000
    position.var_margin.currency = "usd"
    position.var_margin.units = -8
    position.var_margin.nano = -250000000
    position.var_margin_settled.currency = "rub"
    position.var_margin_settled.units = 2
    virtual = response.virtual_positions.add(instrument_uid="virtual", position_uid="v",
                                             ticker="GIFT", class_code="TQBR")
    virtual.quantity.nano = 250000000
    virtual.average_position_price.currency = "rub"
    virtual.average_position_price.units = 10
    virtual.current_price.currency = "usd"
    virtual.current_price.units = 11
    virtual.average_position_price_fifo.currency = "eur"
    virtual.average_position_price_fifo.units = 9
    virtual.expected_yield.units = 1
    virtual.expected_yield_fifo.units = 2
    virtual.daily_yield.currency = "rub"
    virtual.daily_yield.nano = -100000000
    expiry = datetime(2026, 12, 31, tzinfo=timezone.utc)
    virtual.expire_date.FromDatetime(expiry)
    snapshot = map_portfolio_response(decoded(response))
    assert snapshot.account_id == "synthetic-account"
    assert len(snapshot.positions) == len(snapshot.virtual_positions) == 1
    physical = snapshot.positions[0]
    assert physical.instrument_uid == "physical"
    assert physical.class_code == "SPBFUT"
    assert physical.current_nkd == MoneyPosition("rub", Decimal("0.125000001"))
    assert physical.average_position_price_pt == Decimal("123.5")
    assert physical.var_margin == MoneyPosition("usd", Decimal("-8.25"))
    assert physical.var_margin_settled == MoneyPosition("rub", Decimal("2"))
    gift = snapshot.virtual_positions[0]
    assert (gift.position_uid, gift.instrument_uid, gift.ticker, gift.class_code) == (
        "v", "virtual", "GIFT", "TQBR")
    assert gift.quantity == Decimal("0.25")
    assert gift.average_position_price == MoneyPosition("rub", Decimal(10))
    assert gift.current_price == MoneyPosition("usd", Decimal(11))
    assert gift.average_position_price_fifo == MoneyPosition("eur", Decimal(9))
    assert gift.expected_yield == Decimal(1)
    assert gift.expected_yield_fifo == Decimal(2)
    assert gift.daily_yield == MoneyPosition("rub", Decimal("-0.1"))
    assert gift.expire_date == expiry
    assert snapshot.total_amount_portfolio == 0


def test_absent_optional_fields_and_expiry_are_not_invented():
    response = operations_pb2.PortfolioResponse(account_id="synthetic-account")
    response.positions.add(instrument_uid="physical")
    response.virtual_positions.add(instrument_uid="virtual")
    generated = decoded(response)
    snapshot = map_portfolio_response(generated)
    assert snapshot.positions[0].var_margin_settled is None
    assert snapshot.positions[0].class_code is None
    assert snapshot.virtual_positions[0].expire_date is None
    # The legacy adapter cannot expose the newer generated fields.
    legacy = LegacyPosition(**{
        key: getattr(generated.positions[0], key)
        for key in LegacyPosition.__dataclass_fields__
    })
    mapped = map_portfolio_position(legacy)
    assert mapped.var_margin_settled is None
    assert mapped.class_code is None
    assert map_portfolio_response(decoded(operations_pb2.PortfolioResponse())).virtual_positions == ()


def test_wire_distinguishes_absent_and_explicit_zero_messages():
    response = operations_pb2.PortfolioResponse(account_id="synthetic-account")
    response.total_amount_portfolio.SetInParent()
    missing = response.positions.add(instrument_uid="missing")
    present = response.positions.add(instrument_uid="present")
    present.current_nkd.currency = "rub"
    present.average_position_price_pt.SetInParent()
    present.var_margin.currency = "usd"
    present.var_margin_settled.currency = "rub"
    response.virtual_positions.add(instrument_uid="missing-date")
    epoch = response.virtual_positions.add(instrument_uid="epoch")
    epoch.expire_date.SetInParent()
    snapshot = map_portfolio_response(operations_pb2.PortfolioResponse.FromString(
        response.SerializeToString()))
    a, b = snapshot.positions
    assert a.instrument_uid == missing.instrument_uid
    assert a.current_nkd is a.average_position_price_pt is a.var_margin is a.var_margin_settled is None
    assert b.current_nkd == MoneyPosition("rub", Decimal(0))
    assert b.average_position_price_pt == Decimal(0)
    assert b.var_margin == MoneyPosition("usd", Decimal(0))
    assert b.var_margin_settled == MoneyPosition("rub", Decimal(0))
    assert "current_price" in a.missing_message_fields
    assert "average_position_price_pt" in a.missing_message_fields
    assert "average_position_price_pt" not in b.missing_message_fields
    assert "total_amount_portfolio" not in snapshot.missing_message_fields
    assert "total_amount_bonds" in snapshot.missing_message_fields
    assert snapshot.total_amount_bonds == Decimal(0)  # legacy projection, not evidence
    assert snapshot.virtual_positions[0].expire_date is None
    assert "expire_date" in snapshot.virtual_positions[0].missing_message_fields
    assert snapshot.virtual_positions[1].expire_date == datetime(1970, 1, 1, tzinfo=timezone.utc)
    assert "expire_date" not in snapshot.virtual_positions[1].missing_message_fields
    legacy = map_portfolio_response(decoded(response))
    assert legacy.missing_message_fields is None
    assert legacy.positions[0].missing_message_fields is None
    assert legacy.virtual_positions[0].missing_message_fields is None


def test_portfolio_presence_ledger_covers_all_pinned_singular_message_fields():
    response = operations_pb2.PortfolioResponse()
    response.positions.add()
    response.virtual_positions.add()
    snapshot = map_portfolio_response(response)
    pairs = ((response, snapshot), (response.positions[0], snapshot.positions[0]),
             (response.virtual_positions[0], snapshot.virtual_positions[0]))
    for wire, model in pairs:
        expected = {field.name for field in wire.DESCRIPTOR.fields
                    if field.message_type is not None and not field.is_repeated}
        assert set(model.missing_message_fields) == expected
        assert len(model.missing_message_fields) == len(expected)
