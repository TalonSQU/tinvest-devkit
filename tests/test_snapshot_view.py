from dataclasses import replace
from decimal import Decimal

import pytest

from tinvest_devkit import snapshot_view as view
from tinvest_devkit.broker_reports import ReportTime
from tinvest_devkit.market_recovery import SnapshotSessionEvent, SnapshotSessionGap
from tinvest_devkit.market_stream import (
    MarketStreamError, PriceSubscription, PriceStreamReady, PriceStreamPing,
    StreamLastPrice, StreamOrderBook, BookStreamReady, StreamBookType,
)
from tinvest_devkit.models import OrderBookLevel

UID = "uid"
NOW = 10_000_000_000
AGE = 2_000_000_000
STATUS = view.SnapshotStatus


def ready():
    return PriceStreamReady("stream", (PriceSubscription(UID, "sub"),))


def price(seconds=9, nanos=0, source=1, value=10):
    return StreamLastPrice(UID, "", "", "", Decimal(value), ReportTime(seconds, nanos), source)


def event(generation, value):
    return SnapshotSessionEvent(generation, value)


def ping():
    return PriceStreamPing(ReportTime(10, 0), "stream")


@pytest.fixture
def clock(monkeypatch):
    state = {"wall": NOW, "mono": 100}
    monkeypatch.setattr(view, "time_ns", lambda: state["wall"])
    monkeypatch.setattr(view, "monotonic_ns", lambda: state["mono"])
    return state


def new_view(*events, price=True):
    def source():
        yield from events
    return view.SnapshotView(source(), (UID,), price=price)


def read(snapshot, source=1, limit=AGE):
    return snapshot.read(UID, max_age_ns=limit, price_type=source)


def test_ack_ping_do_not_create_snapshot_and_source_is_separate(clock):
    snapshot = new_view(event(1, ping()), event(1, ready()), event(1, price()),
                        event(1, price(source=2, value=11)), event(1, ping()))
    assert read(snapshot).status is STATUS.MISSING
    next(snapshot)
    next(snapshot)
    assert read(snapshot).status is STATUS.MISSING
    next(snapshot)
    assert read(snapshot).value.price == Decimal(10)
    assert read(snapshot, 2).status is STATUS.MISSING
    next(snapshot)
    assert read(snapshot, 2).value.price == Decimal(11)
    clock["mono"] += AGE
    next(snapshot)
    assert read(snapshot).status is STATUS.EXPIRED and read(snapshot).value is None


def test_gap_and_new_generation_invalidate_all_old_values(clock):
    snapshot = new_view(event(1, ready()), event(1, price()),
                        SnapshotSessionGap(1, "EOF", True),
                        event(2, ping()), event(2, ready()), event(2, price(seconds=10)),
                        SnapshotSessionGap(2, "EOF", False))
    next(snapshot)
    next(snapshot)
    assert read(snapshot).status is STATUS.OBSERVED_WITHIN_AGE_LIMIT
    next(snapshot)
    assert read(snapshot).status is STATUS.GAP and read(snapshot).value is None
    next(snapshot)
    next(snapshot)
    assert read(snapshot).status is STATUS.MISSING
    next(snapshot)
    assert read(snapshot).generation == 2 and read(snapshot).value.time.seconds == 10
    next(snapshot)
    assert read(snapshot).status is STATUS.GAP
    snapshot.close()
    assert read(snapshot).status is STATUS.CLOSED


def test_duplicate_does_not_refresh_and_wall_rollback_does_not_reduce_age(clock):
    item = price()
    snapshot = new_view(event(1, ready()), event(1, item), event(1, item))
    next(snapshot)
    next(snapshot)
    clock["wall"] = NOW - 500_000_000
    clock["mono"] += 1_000_000_001
    next(snapshot)
    result = read(snapshot)
    assert result.status is STATUS.EXPIRED and result.age_ns == 2_000_000_001
    assert result.value is None


@pytest.mark.parametrize("bad", [price(seconds=8), price(value=99)])
def test_conflicting_or_older_sample_needs_strictly_newer_observation(clock, bad):
    item = price()
    snapshot = new_view(event(1, ready()), event(1, item), event(1, bad),
                        event(1, item), event(1, price(nanos=1)))
    next(snapshot)
    next(snapshot)
    next(snapshot)
    assert read(snapshot).status is STATUS.CONFLICT
    next(snapshot)
    assert read(snapshot).status is STATUS.CONFLICT
    next(snapshot)
    assert read(snapshot).status is STATUS.OBSERVED_WITHIN_AGE_LIMIT


def test_future_at_receipt_and_unknown_source_not_usable(clock):
    snapshot = new_view(event(1, ready()), event(1, price(seconds=11)),
                        event(1, price(source=0)), event(1, price(source=99)))
    next(snapshot)
    next(snapshot)
    assert read(snapshot).status is STATUS.FUTURE
    clock["wall"] += AGE
    next(snapshot)
    next(snapshot)
    assert read(snapshot).status is STATUS.FUTURE
    assert read(snapshot, 2).status is STATUS.MISSING


def test_negative_monotonic_delta_not_usable(clock):
    snapshot = new_view(event(1, ready()), event(1, price()))
    next(snapshot)
    next(snapshot)
    clock["mono"] -= 1
    assert read(snapshot).status is STATUS.CLOCK_ERROR


@pytest.mark.parametrize("envelope", [event(1, price()), event(2, ready()),
                                    event(1, replace(ready(), subscriptions=()))])
def test_bad_event_sequence_closes_view(clock, envelope):
    snapshot = new_view(envelope)
    with pytest.raises(MarketStreamError):
        next(snapshot)
    assert read(snapshot).status is STATUS.CLOSED


def test_gap_before_any_ack_and_consecutive_failed_sessions(clock):
    snapshot = new_view(SnapshotSessionGap(1, "UNAVAILABLE", True),
                        SnapshotSessionGap(2, "UNAVAILABLE", True),
                        event(3, ready()), event(3, price()))
    next(snapshot)
    next(snapshot)
    assert read(snapshot).generation == 2 and read(snapshot).status is STATUS.GAP
    next(snapshot)
    next(snapshot)
    assert read(snapshot).generation == 3 and read(snapshot).value == price()


def test_book_view_and_close_on_source_end(clock):
    book_ready = BookStreamReady("stream", (PriceSubscription(UID, "sub"),), 10, StreamBookType.EXCHANGE)
    book = StreamOrderBook(UID, "", "", "", 10, StreamBookType.EXCHANGE, ReportTime(9, 0),
                           (OrderBookLevel(Decimal(10), 1),), (), None, None)
    snapshot = new_view(event(1, book_ready), event(1, book), price=False)
    next(snapshot)
    next(snapshot)
    result = snapshot.read(UID, max_age_ns=AGE)
    assert result.value == book and result.status is STATUS.OBSERVED_WITHIN_AGE_LIMIT
    with pytest.raises(StopIteration):
        next(snapshot)
    assert snapshot.read(UID, max_age_ns=AGE).status is STATUS.CLOSED


@pytest.mark.parametrize("source,limit", [(None, AGE), (0, AGE), (True, AGE),
                                         (1, 0), (1, True)])
def test_invalid_read_policy(clock, source, limit):
    snapshot = new_view()
    with pytest.raises(ValueError):
        read(snapshot, source, limit)
