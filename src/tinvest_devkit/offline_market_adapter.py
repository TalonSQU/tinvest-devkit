"""Capture a current observed exchange book for historical/offline simulation.

This adapter reads an already-open local view; it does not pull the network,
prove remote health, authorize a trade or keep a reusable live permission.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from time import monotonic_ns, time_ns

from .market_stream import StreamBookType, StreamOrderBook
from .snapshot_view import SnapshotStatus, SnapshotView
from .offline_execution import (
    BookLevel, CashInstrument, ExchangeBook, Kind, OrderIntent, RiskLimits,
    SimulationPreview, preview_order,
)


class SnapshotUnavailable(ValueError):
    """No usable observation under the explicit local policy."""


@dataclass(frozen=True, repr=False)
class CapturedOfflineOrder:
    book: ExchangeBook
    as_of_ns: int
    generation: int
    observed_age_ns: int
    preview: SimulationPreview


def _check_observed_limit_bounds(row: StreamOrderBook, intent: OrderIntent) -> None:
    """Check only reported price bounds, not broker permission or replay evidence."""
    if intent.kind is not Kind.LIMIT:
        return
    lower, upper = row.limit_down, row.limit_up
    for bound in (lower, upper):
        if bound is not None and (type(bound) is not Decimal or not bound.is_finite()
                                  or bound <= 0):
            raise SnapshotUnavailable("INVALID_PRICE_BOUNDS")
    if lower is not None and upper is not None and lower > upper:
        raise SnapshotUnavailable("INVALID_PRICE_BOUNDS")
    price = intent.limit_price
    if ((lower is not None and price < lower)
            or (upper is not None and price > upper)):
        raise SnapshotUnavailable("LIMIT_PRICE_OUTSIDE_OBSERVED_BOUNDS")


def preview_from_book_view(view: SnapshotView, intent: OrderIntent, instrument: CashInstrument,
                           limits: RiskLimits) -> CapturedOfflineOrder:
    """Read anew, preserve observation time/age, and build an offline preview.

    The caller continues pulling its stream. Only exchange-source snapshots
    qualify; currency and cash asset terms come explicitly from the caller.
    Captured inputs can later be replayed as historical simulation, not as
    evidence of current market freshness. Reported limit-price bounds are
    checked at capture only, not included in the v1 input digest.
    """
    if (type(view) is not SnapshotView or type(intent) is not OrderIntent
            or type(instrument) is not CashInstrument or type(limits) is not RiskLimits):
        raise ValueError("explicit view and offline inputs required")
    if (intent.instrument_uid != instrument.instrument_uid
            or limits.instrument_uid != instrument.instrument_uid
            or limits.account_id != intent.account_id or limits.currency != instrument.currency):
        raise SnapshotUnavailable("SCOPE_MISMATCH")
    started = monotonic_ns()
    read = view.read(instrument.instrument_uid, max_age_ns=limits.max_age_ns)
    if read.status is not SnapshotStatus.OBSERVED_WITHIN_AGE_LIMIT:
        raise SnapshotUnavailable(read.status.value)
    row = read.value
    if (type(row) is not StreamOrderBook or row.book_type is not StreamBookType.EXCHANGE
            or row.instrument_uid != instrument.instrument_uid
            or type(read.generation) is not int or read.generation <= 0):
        raise SnapshotUnavailable("EXCHANGE_BOOK_REQUIRED")
    if (type(row.depth) is not int or row.depth not in (1, 10, 20, 30, 40, 50)
            or max(len(row.bids), len(row.asks)) > row.depth):
        raise SnapshotUnavailable("INVALID_BOOK_DEPTH")
    _check_observed_limit_bounds(row, intent)
    stamp = row.time.seconds * 1_000_000_000 + row.time.nanos
    try:
        book = ExchangeBook(instrument.instrument_uid, instrument.currency, stamp,
                            tuple(BookLevel(level.price, level.quantity_lots) for level in row.bids),
                            tuple(BookLevel(level.price, level.quantity_lots) for level in row.asks))
    except ValueError:
        raise SnapshotUnavailable("INVALID_CASH_BOOK") from None
    as_of = time_ns()
    elapsed = monotonic_ns() - started
    if elapsed < 0:
        raise SnapshotUnavailable("CLOCK_ERROR")
    if type(read.age_ns) is not int or read.age_ns < 0 or as_of < stamp:
        raise SnapshotUnavailable("INVALID_BOOK_AGE")
    # Include the whole adapter call as a conservative bound on elapsed
    # monotonic time since the view computed its age; UTC alone can roll back.
    observed_age = max(read.age_ns + elapsed, as_of - stamp)
    if observed_age > limits.max_age_ns:
        raise SnapshotUnavailable("EXPIRED")
    result = preview_order(intent, instrument, book, limits, as_of_ns=as_of)
    return CapturedOfflineOrder(book, as_of, read.generation, observed_age, result)
