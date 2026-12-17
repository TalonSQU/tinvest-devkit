"""Explicit bounded reconnection, with observable gaps and session generations."""
from __future__ import annotations

from contextlib import contextmanager, closing
from dataclasses import dataclass
from time import sleep

from tinvest_devkit.config import Settings
from tinvest_devkit.market_stream import (
    MAX_STREAM_MESSAGES, MarketStreamError, MarketStreamInterrupted,
    PriceStreamPing, PriceStreamReady, StreamLastPrice,
    BookStreamReady, StreamOrderBook, StreamBookType,
    _validate_stream, open_last_price_stream, open_order_book_stream,
)


@dataclass(frozen=True)
class SnapshotSessionEvent:
    generation: int
    event: PriceStreamReady | BookStreamReady | PriceStreamPing | StreamLastPrice | StreamOrderBook


@dataclass(frozen=True)
class SnapshotSessionGap:
    generation: int
    reason: str
    retrying: bool


def _recover(opener, max_sessions):
    for generation in range(1, max_sessions + 1):
        try:
            with opener() as stream:
                while True:
                    yield SnapshotSessionEvent(generation, next(stream))
        except MarketStreamError as error:
            reason = error.reason if isinstance(error, MarketStreamInterrupted) else "PROTOCOL_ERROR"
            retrying = (isinstance(error, MarketStreamInterrupted) and error.retryable
                        and generation < max_sessions)
            # Old RPC and channel are closed before a gap is delivered or retried.
            yield SnapshotSessionGap(generation, reason, retrying)
            if not retrying:
                raise
            # Only on explicit further consumption, not in the background.
            sleep(2 ** (generation - 1))


def _validate_recovery(settings, uids, duration, ping, messages, sessions):
    _validate_stream(settings, uids, duration, ping, messages)
    if type(sessions) is not int or not 1 <= sessions <= 5:
        raise ValueError("max_sessions must be an integer in [1, 5]")


@contextmanager
def open_recovering_last_price_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                                     duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                                     max_messages: int = MAX_STREAM_MESSAGES, max_sessions: int = 3):
    """Pull-only opt-in recovery. Discard old snapshots on every gap.

    One finite RPC per session; a new ack and observation never establish
    gap-free history. Only EOF, deadline and UNAVAILABLE permit another
    attempt; the same pinned TLS policy applies. No retry on wire errors.
    A final gap is emitted before raising the final sanitized stream error.
    Per-session message and RPC budgets; no overall wall-clock guarantee
    (consumer controls iteration). Context exit closes the current RPC.
    """
    _validate_recovery(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages, max_sessions)

    def opener():
        return open_last_price_stream(settings, instrument_uids,
                                      duration_seconds=duration_seconds, ping_delay_ms=ping_delay_ms,
                                      max_messages=max_messages)

    with closing(_recover(opener, max_sessions)) as events:
        yield events


@contextmanager
def open_recovering_order_book_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                                     depth: int = 20, book_type: StreamBookType = StreamBookType.ALL,
                                     duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                                     max_messages: int = MAX_STREAM_MESSAGES, max_sessions: int = 3):
    """Same bounded recovery for consistent order book snapshots."""
    _validate_recovery(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages, max_sessions)
    if type(depth) is not int or depth not in (1, 10, 20, 30, 40, 50):
        raise ValueError("unsupported order book depth")
    if not isinstance(book_type, StreamBookType):
        raise ValueError("explicit StreamBookType required")

    def opener():
        return open_order_book_stream(settings, instrument_uids, depth=depth, book_type=book_type,
                                      duration_seconds=duration_seconds, ping_delay_ms=ping_delay_ms,
                                      max_messages=max_messages)

    with closing(_recover(opener, max_sessions)) as events:
        yield events
