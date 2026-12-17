from dataclasses import replace
from decimal import Decimal, localcontext

import pytest

from tinvest_devkit.offline_execution import (
    BookLevel, CashAsset, CashInstrument, ExchangeBook, Kind, OfflineSimulator, OrderIntent,
    Outcome, Remainder, RiskLimits, Side, TimeInForce, preview_order,
)

UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
INTENT = "e6123145-9665-43e0-8413-cd61b8aa9b14"
REQUEST = "e6123145-9665-43e0-8413-cd61b8aa9b15"
ACCOUNT = "synthetic-account"
NOW = 10_000_000_000
D = Decimal
INSTRUMENT = CashInstrument(UID, CashAsset.SHARE, "rub", 10, D("0.01"))
BOOK = ExchangeBook(UID, "rub", NOW - 1, (BookLevel(D("99"), 4), BookLevel(D("98"), 6)),
                    (BookLevel(D("100"), 2), BookLevel(D("101"), 3)))
LIMITS = RiskLimits(ACCOUNT, UID, "rub", 10, D("10000"), D("10005"), 10, D("5"), 100, True)
INTENT_BUY = OrderIntent(INTENT, REQUEST, ACCOUNT, UID, Side.BUY, Kind.LIMIT, 4,
                         D("101"), TimeInForce.DAY)


def preview(intent=INTENT_BUY, instrument=INSTRUMENT, book=BOOK, limits=LIMITS, now=NOW):
    return preview_order(intent, instrument, book, limits, as_of_ns=now)


def test_buy_walks_visible_levels_and_reserves_full_limit():
    with localcontext() as context:
        context.prec = 3  # actual values must not round at caller precision
        result = preview()
    assert result.outcome is Outcome.FULL
    assert [fill.quantity_lots for fill in result.fills] == [2, 2]
    assert [fill.quantity_pieces for fill in result.fills] == [20, 20]
    assert result.gross == D("4020") and result.checked_order_gross == D("4040")
    assert result.remaining_lots == 0 and result.remainder is Remainder.NONE


@pytest.mark.parametrize("tif,outcome,filled,remainder", [
    (TimeInForce.DAY, Outcome.PARTIAL, 2, Remainder.RESTING_NOT_MODELED),
    (TimeInForce.FILL_AND_KILL, Outcome.PARTIAL, 2, Remainder.CANCELLED_IN_MODEL),
    (TimeInForce.FILL_OR_KILL, Outcome.NO_FILL, 0, Remainder.CANCELLED_IN_MODEL),
])
def test_limit_remainder_is_explicit(tif, outcome, filled, remainder):
    item = replace(INTENT_BUY, limit_price=D("100"), time_in_force=tif)
    result = preview(item)
    assert (result.outcome, result.filled_lots, result.remainder) == (outcome, filled, remainder)
    assert result.remaining_lots == 4 - filled
    assert result.gross == D(1000 * filled)
    assert result.checked_order_gross == D(4000)


def test_market_requires_visible_full_depth():
    item = replace(INTENT_BUY, kind=Kind.MARKET, limit_price=None, time_in_force=None)
    assert preview(item).gross == D(4020)
    result = preview(replace(item, quantity_lots=6))
    assert result.reason == "INSUFFICIENT_VISIBLE_LIQUIDITY"
    assert result.outcome is Outcome.REJECTED and not result.fills


def test_sell_no_short_and_visible_gross_over_limit():
    item = replace(INTENT_BUY, side=Side.SELL, quantity_lots=5, limit_price=D("98"))
    result = preview(item)
    assert result.gross == result.checked_order_gross == D(4940)
    assert preview(item, limits=replace(LIMITS, long_lots_available=4)).reason == "NO_SHORT"
    assert preview(item, limits=replace(LIMITS, max_order_gross=D(4939))).reason == "GROSS_LIMIT"


@pytest.mark.parametrize("change,reason", [
    ({"enabled": False}, "DISABLED"), ({"max_order_lots": 3}, "LOT_LIMIT"),
    ({"max_order_gross": D(4039)}, "GROSS_LIMIT"),
    ({"cash_available": D(4044)}, "CASH_LIMIT"), ({"account_id": "other"}, "SCOPE_MISMATCH"),
])
def test_risk_rejects_without_fills(change, reason):
    result = preview(limits=replace(LIMITS, **change))
    assert result.outcome is Outcome.REJECTED and result.reason == reason and not result.fills


def test_age_and_tick_and_currency():
    assert preview(now=NOW + 100).reason == "BOOK_AGE"
    assert preview(now=NOW - 2).reason == "BOOK_AGE"
    assert preview(replace(INTENT_BUY, limit_price=D("101.001"))).reason == "PRICE_TICK"
    assert preview(book=replace(BOOK, currency="usd")).reason == "SCOPE_MISMATCH"


@pytest.mark.parametrize("change", [
    {"quantity_lots": True}, {"quantity_lots": 0}, {"request_id": INTENT},
    {"request_id": "not-uuid"}, {"limit_price": 1.0}, {"limit_price": D("NaN")},
    {"limit_price": D("0.0000000001")}, {"kind": Kind.MARKET}, {"time_in_force": None},
])
def test_invalid_intent_rejected_at_construction(change):
    with pytest.raises(ValueError):
        replace(INTENT_BUY, **change)


def test_invalid_book_shapes():
    with pytest.raises(ValueError):
        replace(BOOK, asks=tuple(reversed(BOOK.asks)))
    with pytest.raises(ValueError):
        replace(BOOK, asks=(BookLevel(D(99), 1),))
    with pytest.raises(ValueError):
        replace(BOOK, asks=(BOOK.asks[0], BOOK.asks[0]))


def test_confirmation_recomputes_inputs_idempotency_and_budget(monkeypatch):
    import socket
    def forbidden(*args, **kwargs):
        pytest.fail("offline simulator attempted network")
    monkeypatch.setattr(socket, "socket", forbidden)
    simulator = OfflineSimulator(max_records=1)
    result = preview()
    kwargs = dict(as_of_ns=NOW, approved_digest=result.digest)
    with pytest.raises(ValueError, match="confirmation"):
        simulator.confirm(INTENT_BUY, INSTRUMENT, BOOK, replace(LIMITS, fee_reserve=D(6)), **kwargs)
    assert not simulator.records
    first = simulator.confirm(INTENT_BUY, INSTRUMENT, BOOK, LIMITS, **kwargs)
    assert simulator.confirm(INTENT_BUY, INSTRUMENT, BOOK, LIMITS, **kwargs) is first
    changed = replace(INTENT_BUY, quantity_lots=3)
    with pytest.raises(ValueError, match="request ID"):
        simulator.confirm(changed, INSTRUMENT, BOOK, LIMITS, as_of_ns=NOW, approved_digest=preview(changed).digest)
    second = replace(INTENT_BUY, request_id=UID)
    with pytest.raises(ValueError, match="intent ID"):
        simulator.confirm(second, INSTRUMENT, BOOK, LIMITS, as_of_ns=NOW, approved_digest=preview(second).digest)
    second = replace(INTENT_BUY, intent_id=REQUEST, request_id=INTENT)
    with pytest.raises(ValueError, match="budget"):
        simulator.confirm(second, INSTRUMENT, BOOK, LIMITS, as_of_ns=NOW, approved_digest=preview(second).digest)
    assert simulator.records == (first,) and ACCOUNT not in repr(first)


def test_rejected_preview_cannot_be_confirmed():
    limits = replace(LIMITS, enabled=False)
    simulator = OfflineSimulator()
    with pytest.raises(ValueError, match="rejected"):
        simulator.confirm(INTENT_BUY, INSTRUMENT, BOOK, limits, as_of_ns=NOW,
                          approved_digest=preview(limits=limits).digest)
    assert not simulator.records


def test_concurrent_confirmation_returns_single_record():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    simulator = OfflineSimulator()
    digest = preview().digest
    barrier = Barrier(8)
    def confirm():
        barrier.wait(timeout=5)
        return simulator.confirm(INTENT_BUY, INSTRUMENT, BOOK, LIMITS,
                                 as_of_ns=NOW, approved_digest=digest)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = [future.result(timeout=10) for future in [pool.submit(confirm) for _ in range(8)]]
    assert all(record is results[0] for record in results)
    assert simulator.records == (results[0],)
