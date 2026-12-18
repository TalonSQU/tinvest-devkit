from dataclasses import replace
from decimal import Decimal

import pytest

from tinvest_devkit import offline_market_adapter as adapter
from tinvest_devkit import snapshot_view as views
from tinvest_devkit.broker_reports import ReportTime
from tinvest_devkit.market_recovery import SnapshotSessionEvent, SnapshotSessionGap
from tinvest_devkit.market_stream import (
    BookStreamReady, PriceSubscription, StreamBookType, StreamOrderBook,
)
from tinvest_devkit.models import OrderBookLevel
from tinvest_devkit.offline_execution import (
    CashAsset, CashInstrument, Kind, OrderIntent, Outcome, RiskLimits, Side,
    TimeInForce, preview_order,
)
from tinvest_devkit.simulation_journal import open_simulation_journal

D = Decimal
UID = "e6123145-9665-43e0-8413-cd61b8aa9b13"
INTENT_ID = "e6123145-9665-43e0-8413-cd61b8aa9b14"
REQUEST_ID = "e6123145-9665-43e0-8413-cd61b8aa9b15"
ACCOUNT = "synthetic-account"
NOW = 10_000_000_000
INSTRUMENT = CashInstrument(UID, CashAsset.SHARE, "rub", 10, D("0.01"))
LIMITS = RiskLimits(ACCOUNT, UID, "rub", 10, D("10000"), D("10005"), 10, D(5), 1000, True)
INTENT = OrderIntent(INTENT_ID, REQUEST_ID, ACCOUNT, UID, Side.BUY, Kind.LIMIT, 3,
                     D(101), TimeInForce.DAY)


def source_book(kind=StreamBookType.EXCHANGE):
    return StreamOrderBook(UID, "", "TEST", "TQBR", 10, kind, ReportTime(9, 999999999),
                           (OrderBookLevel(D(99), 4),),
                           (OrderBookLevel(D(100), 2), OrderBookLevel(D(101), 3)), None, None)


def new_view(book=None):
    if book is None:
        book = source_book()
    ready = BookStreamReady("stream", (PriceSubscription(UID, "sub"),), book.depth, book.book_type)
    def events():
        yield SnapshotSessionEvent(1, ready)
        yield SnapshotSessionEvent(1, book)
        yield SnapshotSessionGap(1, "EOF", False)
    return views.SnapshotView(events(), (UID,), price=False)


@pytest.fixture
def clock(monkeypatch):
    state = {"wall": NOW, "mono": 100}
    for module in (adapter, views):
        monkeypatch.setattr(module, "time_ns", lambda: state["wall"])
        monkeypatch.setattr(module, "monotonic_ns", lambda: state["mono"])
    return state


def test_observation_to_preview_to_durable_journal(clock, tmp_path):
    view = new_view()
    try:
        next(view)
        next(view)
        captured = adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
        assert captured.generation == 1 and captured.observed_age_ns == 1
        assert captured.book.market_time_ns == NOW - 1
        assert captured.preview.outcome is Outcome.FULL and captured.preview.gross == D(3010)
        assert captured.preview == preview_order(INTENT, INSTRUMENT, captured.book, LIMITS, as_of_ns=NOW)
        path = tmp_path / "offline.sqlite"
        with open_simulation_journal(path) as journal:
            record = journal.confirm(INTENT, INSTRUMENT, captured.book, LIMITS,
                                     as_of_ns=captured.as_of_ns, approved_digest=captured.preview.digest)
            assert record.preview == captured.preview
        next(view)
        with pytest.raises(adapter.SnapshotUnavailable, match="GAP"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
        # Replaying old exact inputs remains historical simulation, not live capture.
        with open_simulation_journal(path) as journal:
            assert journal.confirm(INTENT, INSTRUMENT, captured.book, LIMITS,
                                   as_of_ns=captured.as_of_ns, approved_digest=captured.preview.digest) == record
    finally:
        view.close()


@pytest.mark.parametrize("kind", [StreamBookType.DEALER, StreamBookType.ALL])
def test_nonexchange_book_rejected(clock, kind):
    view = new_view(source_book(kind))
    try:
        next(view)
        next(view)
        with pytest.raises(adapter.SnapshotUnavailable, match="EXCHANGE_BOOK_REQUIRED"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
    finally:
        view.close()


def test_stale_monotonic_even_when_wall_unchanged(clock):
    view = new_view()
    try:
        with pytest.raises(adapter.SnapshotUnavailable, match="MISSING"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
        next(view)
        next(view)
        clock["mono"] += 1000
        with pytest.raises(adapter.SnapshotUnavailable, match="EXPIRED"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
    finally:
        view.close()
    with pytest.raises(adapter.SnapshotUnavailable, match="CLOSED"):
        adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)


def test_age_increases_during_capture(clock, monkeypatch):
    view = new_view()
    try:
        next(view)
        next(view)
        times = iter((100, 1100))
        monkeypatch.setattr(adapter, "monotonic_ns", lambda: next(times))
        with pytest.raises(adapter.SnapshotUnavailable, match="EXPIRED"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
    finally:
        view.close()


def test_invalid_cash_book_and_scope(clock):
    view = new_view(replace(source_book(), asks=(OrderBookLevel(D(99), 1),)))
    try:
        next(view)
        next(view)
        with pytest.raises(adapter.SnapshotUnavailable, match="INVALID_CASH_BOOK"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, LIMITS)
        with pytest.raises(adapter.SnapshotUnavailable, match="SCOPE_MISMATCH"):
            adapter.preview_from_book_view(view, INTENT, INSTRUMENT, replace(LIMITS, account_id="other"))
    finally:
        view.close()


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
@pytest.mark.parametrize("lower, upper, price, error", [
    (D(100), D(102), D(100), None),
    (D(100), D(102), D(102), None),
    (D(100), D(102), D(99), "LIMIT_PRICE_OUTSIDE_OBSERVED_BOUNDS"),
    (D(100), D(102), D(103), "LIMIT_PRICE_OUTSIDE_OBSERVED_BOUNDS"),
    (None, D(100), D(101), "LIMIT_PRICE_OUTSIDE_OBSERVED_BOUNDS"),
    (D(102), None, D(101), "LIMIT_PRICE_OUTSIDE_OBSERVED_BOUNDS"),
    (None, D(101), D(101), None),
    (D(101), None, D(101), None),
    (None, None, D(101), None),
    (D(102), D(100), D(101), "INVALID_PRICE_BOUNDS"),
    (D(0), None, D(101), "INVALID_PRICE_BOUNDS"),
    (None, D("NaN"), D(101), "INVALID_PRICE_BOUNDS"),
    (None, D("Infinity"), D(101), "INVALID_PRICE_BOUNDS"),
])
def test_reported_limit_price_bounds(clock, side, lower, upper, price, error):
    view = new_view(replace(source_book(), limit_down=lower, limit_up=upper))
    intent = replace(INTENT, side=side, limit_price=price)
    try:
        next(view)
        next(view)
        if error is not None:
            with pytest.raises(adapter.SnapshotUnavailable, match=error):
                adapter.preview_from_book_view(view, intent, INSTRUMENT, LIMITS)
        else:
            capture = adapter.preview_from_book_view(view, intent, INSTRUMENT, LIMITS)
            assert capture.preview == preview_order(intent, INSTRUMENT, capture.book,
                                                    LIMITS, as_of_ns=capture.as_of_ns)
    finally:
        view.close()


def test_market_preview_unchanged_by_reported_limit_order_bounds(clock):
    view = new_view(replace(source_book(), limit_down=D(99), limit_up=D(101)))
    intent = replace(INTENT, kind=Kind.MARKET, limit_price=None, time_in_force=None)
    try:
        next(view)
        next(view)
        capture = adapter.preview_from_book_view(view, intent, INSTRUMENT, LIMITS)
        assert capture.preview.outcome is Outcome.FULL
        assert capture.preview == preview_order(intent, INSTRUMENT, capture.book,
                                                LIMITS, as_of_ns=capture.as_of_ns)
    finally:
        view.close()
