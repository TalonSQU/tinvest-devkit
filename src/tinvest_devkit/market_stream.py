"""Bounded pull-based, read-only market stream on the pinned SDK TLS channel."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from threading import current_thread

import grpc
from t_tech.invest.grpc import marketdata_pb2, marketdata_pb2_grpc

from tinvest_devkit import _transport
from tinvest_devkit.broker_reports import ReportTime
from tinvest_devkit.catalog import require_uid
from tinvest_devkit.config import Settings
from tinvest_devkit.mapper import quotation_to_decimal

MAX_STREAM_UIDS = 100
MAX_STREAM_SECONDS = 3600
MAX_STREAM_MESSAGES = 100_000


class MarketStreamError(RuntimeError):
    """Stream interrupted or invalid; previous observations may be stale."""


@dataclass(frozen=True)
class PriceSubscription:
    instrument_uid: str
    subscription_id: str


@dataclass(frozen=True)
class PriceStreamReady:
    stream_id: str
    subscriptions: tuple[PriceSubscription, ...]


@dataclass(frozen=True)
class PriceStreamPing:
    time: ReportTime
    stream_id: str


@dataclass(frozen=True)
class StreamLastPrice:
    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    price: Decimal
    time: ReportTime
    price_type: int


def _time(value):
    if not value.HasField("time"):
        raise MarketStreamError("stream timestamp absent")
    stamp = value.time
    if not -62135596800 <= stamp.seconds <= 253402300799 or not 0 <= stamp.nanos < 1_000_000_000:
        raise MarketStreamError("invalid stream timestamp")
    return ReportTime(stamp.seconds, stamp.nanos)


def _identity(value, field):
    try:
        return require_uid(value, field)
    except ValueError:
        raise MarketStreamError("invalid stream identity") from None


class LastPriceStream:
    """Single-thread pull iterator. No app queue, replay, or implicit reconnect."""
    def __init__(self, call, uids, max_messages):
        self._call = call
        self._uids = uids
        self._confirmed = {}
        self._stream_id = None
        self._owner = current_thread()
        self._remaining = max_messages
        self._closed = False

    def __iter__(self):
        return self

    def _accept_stream_id(self, identity):
        _identity(identity, "stream_id")
        if self._stream_id is not None and self._stream_id != identity:
            raise MarketStreamError("stream identity changed")
        self._stream_id = identity

    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscribe_last_price_response":
            rows = response.subscribe_last_price_response.last_price_subscriptions
            if not rows:
                raise MarketStreamError("empty subscription acknowledgement")
            for row in rows:
                uid = row.instrument_uid
                if uid not in self._uids or uid in self._confirmed:
                    raise MarketStreamError("unexpected or repeated subscription identity")
                if row.subscription_status != 1 or row.subscription_action != 1:
                    raise MarketStreamError("subscription not acknowledged as successful")
                self._accept_stream_id(row.stream_id)
                _identity(row.subscription_id, "subscription_id")
                if row.subscription_id in self._confirmed.values():
                    raise MarketStreamError("duplicate subscription ID")
                self._confirmed[uid] = row.subscription_id
            if len(self._confirmed) == len(self._uids):
                return PriceStreamReady(self._stream_id, tuple(
                    PriceSubscription(uid, self._confirmed[uid]) for uid in self._uids))
            return None
        if variant == "ping":
            ping = response.ping
            self._accept_stream_id(ping.stream_id)
            return PriceStreamPing(_time(ping), ping.stream_id)
        if variant == "last_price":
            row = response.last_price
            if len(self._confirmed) != len(self._uids) or row.instrument_uid not in self._confirmed:
                raise MarketStreamError("price before complete subscription or unexpected UID")
            if not row.HasField("price"):
                raise MarketStreamError("stream price absent")
            return StreamLastPrice(row.instrument_uid, row.figi, row.ticker, row.class_code,
                                   quotation_to_decimal(row.price), _time(row), int(row.last_price_type))
        raise MarketStreamError("unexpected market stream payload")

    def __next__(self):
        if current_thread() is not self._owner:
            raise RuntimeError("market stream belongs to another thread")
        if self._closed:
            raise RuntimeError("market stream is closed")
        try:
            while self._remaining:
                self._remaining -= 1
                event = self._accept(next(self._call))
                if event is not None:
                    return event
            raise MarketStreamError("stream message budget exhausted; new subscription required")
        except StopIteration:
            self.close()
            raise MarketStreamError("stream ended; new subscription required") from None
        except grpc.RpcError as error:
            self.close()
            code = error.code()
            status = code.name if isinstance(code, grpc.StatusCode) else "UNKNOWN"
            raise MarketStreamError(f"stream interrupted ({status})") from None
        except Exception:
            self.close()
            raise

    def close(self):
        if not self._closed:
            self._closed = True
            self._call.cancel()


@contextmanager
def open_last_price_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                           duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                           max_messages: int = MAX_STREAM_MESSAGES):
    """Open a fixed subscription for one finite RPC lifetime.

    Deadline is a total RPC lifetime, not a ping watchdog. No reconnect, replay
    or guarantee of market freshness. After any end, consumers must treat
    observations as potentially stale. All network activity is opt-in here.
    """
    if not isinstance(settings, Settings) or not isinstance(settings.token, str) or not settings.token.strip():
        raise ValueError("valid Settings required")
    if not isinstance(instrument_uids, tuple) or not 1 <= len(instrument_uids) <= MAX_STREAM_UIDS:
        raise ValueError("explicit nonempty UID tuple within subscription budget required")
    for uid in instrument_uids:
        require_uid(uid, "instrument_uid")
    if len(set(instrument_uids)) != len(instrument_uids):
        raise ValueError("duplicate instrument UID")
    timeout = _transport.validate_rpc_timeout(duration_seconds)
    if timeout > MAX_STREAM_SECONDS:
        raise ValueError("stream lifetime exceeds local budget")
    if type(ping_delay_ms) is not int or not 5000 <= ping_delay_ms <= 60000:
        raise ValueError("ping delay must be in [5000, 60000] ms")
    if type(max_messages) is not int or not 1 <= max_messages <= MAX_STREAM_MESSAGES:
        raise ValueError("invalid stream message budget")
    request = marketdata_pb2.MarketDataServerSideStreamRequest()
    request.ping_settings.ping_delay_ms = ping_delay_ms
    request.subscribe_last_price_request.subscription_action = 1
    for uid in instrument_uids:
        request.subscribe_last_price_request.instruments.add(instrument_id=uid)
    with _transport.create_channel(options=[("grpc.enable_retries", 0)]) as channel:
        call = marketdata_pb2_grpc.MarketDataStreamServiceStub(channel).MarketDataServerSideStream(
            request, metadata=_transport.get_metadata(settings.token), timeout=timeout)
        stream = LastPriceStream(call, instrument_uids, max_messages)
        try:
            yield stream
        finally:
            stream.close()
