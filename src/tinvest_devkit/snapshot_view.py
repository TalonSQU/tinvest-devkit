"""Conservative, session-scoped snapshot view; no implied trading suitability."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from threading import current_thread
from time import monotonic_ns, time_ns

from tinvest_devkit.config import Settings
from tinvest_devkit.market_recovery import (
    SnapshotSessionEvent, SnapshotSessionGap, open_recovering_last_price_stream,
    open_recovering_order_book_stream,
)
from tinvest_devkit.market_stream import (
    MAX_STREAM_MESSAGES, BookStreamReady, MarketStreamError, PriceStreamPing,
    PriceStreamReady, StreamBookType, StreamLastPrice, StreamOrderBook,
)

Snapshot = StreamLastPrice | StreamOrderBook


class SnapshotStatus(str, Enum):
    OBSERVED_WITHIN_AGE_LIMIT = "OBSERVED_WITHIN_AGE_LIMIT"
    MISSING = "MISSING"
    GAP = "GAP"
    CLOSED = "CLOSED"
    EXPIRED = "EXPIRED"
    FUTURE = "FUTURE"
    CLOCK_ERROR = "CLOCK_ERROR"
    CONFLICT = "CONFLICT"


@dataclass(frozen=True)
class SnapshotRead:
    status: SnapshotStatus
    generation: int
    value: Snapshot | None = None
    age_ns: int | None = None


@dataclass(frozen=True)
class _Receipt:
    value: Snapshot
    market_ns: int
    wall_ns: int
    monotonic_ns: int
    conflict: bool = False


class SnapshotView:
    """Single-consumer view; must be used inside the opener's context.

    Age is a local policy, not proof of data completeness or remote health.
    A not-yet-consumed disconnect cannot be observed. The caller must keep
    pulling events. Only an observed current-generation snapshot can pass.
    """
    def __init__(self, events, uids, *, price):
        self._events = events
        self._uids = uids
        self._price = price
        self._generation = 0
        self._gap = False
        self._ack = False
        self._closed = False
        self._owner = current_thread()
        self._rows = {}

    def _check_owner(self):
        if current_thread() is not self._owner:
            raise RuntimeError("snapshot view belongs to another thread")

    def __iter__(self):
        return self

    def _accept(self, envelope):
        if not isinstance(envelope, (SnapshotSessionEvent, SnapshotSessionGap)):
            raise MarketStreamError("unexpected snapshot envelope")
        expected = self._generation + 1 if self._generation == 0 or self._gap else self._generation
        if envelope.generation != expected:
            raise MarketStreamError("unexpected snapshot generation")
        self._generation = envelope.generation
        if isinstance(envelope, SnapshotSessionGap):
            self._rows.clear()
            self._ack = False
            self._gap = True
            return
        self._gap = False
        event = envelope.event
        ready_type = PriceStreamReady if self._price else BookStreamReady
        data_type = StreamLastPrice if self._price else StreamOrderBook
        if isinstance(event, PriceStreamPing):
            return
        if isinstance(event, ready_type):
            if self._ack or tuple(row.instrument_uid for row in event.subscriptions) != self._uids:
                raise MarketStreamError("unexpected snapshot acknowledgement")
            self._ack = True
            return
        if not isinstance(event, data_type) or not self._ack or event.instrument_uid not in self._uids:
            raise MarketStreamError("unexpected snapshot observation")
        source = event.price_type if self._price else 0
        # Unknown price types remain visible on the raw event, not in this view.
        if self._price and source not in (1, 2):
            return
        key = (event.instrument_uid, source)
        stamp = event.time.seconds * 1_000_000_000 + event.time.nanos
        previous = self._rows.get(key)
        if previous is not None and stamp <= previous.market_ns:
            if stamp < previous.market_ns or event != previous.value:
                self._rows[key] = _Receipt(previous.value, previous.market_ns,
                                           previous.wall_ns, previous.monotonic_ns, True)
            # Equal duplicate does not refresh receipt age or clear a conflict.
            return
        self._rows[key] = _Receipt(event, stamp, time_ns(), monotonic_ns())

    def __next__(self):
        self._check_owner()
        if self._closed:
            raise RuntimeError("snapshot view closed")
        try:
            event = next(self._events)
            self._accept(event)
            return event
        except BaseException:
            self.close()
            raise

    def read(self, instrument_uid: str, *, max_age_ns: int,
             price_type: int | None = None) -> SnapshotRead:
        """Return no value for unknown, stale, future, conflicted or closed data."""
        self._check_owner()
        if instrument_uid not in self._uids:
            raise ValueError("instrument not requested")
        if type(max_age_ns) is not int or max_age_ns <= 0:
            raise ValueError("positive integer max_age_ns required")
        if self._price:
            if type(price_type) is not int or price_type not in (1, 2):
                raise ValueError("explicit exchange (1) or dealer (2) price type required")
        elif price_type is not None:
            raise ValueError("price_type only applies to last prices")
        def result(status, age=None, value=None):
            return SnapshotRead(status, self._generation, value, age)
        if self._closed:
            return result(SnapshotStatus.CLOSED)
        if self._gap:
            return result(SnapshotStatus.GAP)
        receipt = self._rows.get((instrument_uid, price_type if self._price else 0))
        if receipt is None:
            return result(SnapshotStatus.MISSING)
        if receipt.conflict:
            return result(SnapshotStatus.CONFLICT)
        original_age = receipt.wall_ns - receipt.market_ns
        current_age = time_ns() - receipt.market_ns
        elapsed = monotonic_ns() - receipt.monotonic_ns
        if elapsed < 0:
            return result(SnapshotStatus.CLOCK_ERROR)
        if original_age < 0 or current_age < 0:
            return result(SnapshotStatus.FUTURE)
        age = max(current_age, original_age + elapsed)
        if age > max_age_ns:
            return result(SnapshotStatus.EXPIRED, age)
        return result(SnapshotStatus.OBSERVED_WITHIN_AGE_LIMIT, age, receipt.value)

    def close(self):
        if not self._closed:
            self._closed = True
            self._rows.clear()
            self._events.close()


@contextmanager
def open_last_price_view(settings: Settings, instrument_uids: tuple[str, ...], *,
                         duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                         max_messages: int = MAX_STREAM_MESSAGES, max_sessions: int = 3):
    with open_recovering_last_price_stream(
        settings, instrument_uids, duration_seconds=duration_seconds, ping_delay_ms=ping_delay_ms,
        max_messages=max_messages, max_sessions=max_sessions,
    ) as events:
        view = SnapshotView(events, instrument_uids, price=True)
        try:
            yield view
        finally:
            view.close()


@contextmanager
def open_order_book_view(settings: Settings, instrument_uids: tuple[str, ...], *,
                         depth: int = 20, book_type: StreamBookType = StreamBookType.ALL,
                         duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                         max_messages: int = MAX_STREAM_MESSAGES, max_sessions: int = 3):
    with open_recovering_order_book_stream(
        settings, instrument_uids, depth=depth, book_type=book_type,
        duration_seconds=duration_seconds, ping_delay_ms=ping_delay_ms,
        max_messages=max_messages, max_sessions=max_sessions,
    ) as events:
        view = SnapshotView(events, instrument_uids, price=False)
        try:
            yield view
        finally:
            view.close()
