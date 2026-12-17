"""Bounded pull-based, read-only market stream on the pinned SDK TLS channel."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum, IntEnum
from threading import current_thread

import grpc
from t_tech.invest.grpc import marketdata_pb2, marketdata_pb2_grpc

from tinvest_devkit import _transport
from tinvest_devkit.broker_reports import ReportTime
from tinvest_devkit.catalog import require_uid
from tinvest_devkit.config import Settings
from tinvest_devkit.mapper import quotation_to_decimal
from tinvest_devkit.models import OrderBookLevel
from tinvest_devkit.market_history import TradeSource

MAX_STREAM_UIDS = 100
MAX_STREAM_SECONDS = 3600
MAX_STREAM_MESSAGES = 100_000


class MarketStreamError(RuntimeError):
    """Stream interrupted or invalid; previous observations may be stale."""


class MarketStreamInterrupted(MarketStreamError):
    """Finite transport interruption, with a sanitized reason code."""
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason

    @property
    def retryable(self) -> bool:
        return self.reason in ("EOF", "DEADLINE_EXCEEDED", "UNAVAILABLE")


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


class StreamBookType(IntEnum):
    EXCHANGE = 1
    DEALER = 2
    ALL = 3


@dataclass(frozen=True)
class BookStreamReady:
    stream_id: str
    subscriptions: tuple[PriceSubscription, ...]
    depth: int
    book_type: StreamBookType


@dataclass(frozen=True)
class StreamOrderBook:
    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    depth: int
    book_type: StreamBookType
    time: ReportTime
    bids: tuple[OrderBookLevel, ...]
    asks: tuple[OrderBookLevel, ...]
    limit_up: Decimal | None
    limit_down: Decimal | None


def _time(value, field="time"):
    if not value.HasField(field):
        raise MarketStreamError("stream timestamp absent")
    stamp = getattr(value, field)
    if not -62135596800 <= stamp.seconds <= 253402300799 or not 0 <= stamp.nanos < 1_000_000_000:
        raise MarketStreamError("invalid stream timestamp")
    return ReportTime(stamp.seconds, stamp.nanos)


def _identity(value, field):
    try:
        return require_uid(value, field)
    except ValueError:
        raise MarketStreamError("invalid stream identity") from None


class StreamState(str, Enum):
    """Local iterator lifecycle, not remote health or market freshness."""
    SUBSCRIBING = "SUBSCRIBING"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    CLOSED = "CLOSED"


class _PullStream:
    """Single-thread pull iterator. No app queue, replay, or implicit reconnect."""
    def __init__(self, call, uids, max_messages):
        self._call = call
        self._uids = uids
        self._confirmed = {}
        self._stream_id = None
        self._owner = current_thread()
        self._remaining = max_messages
        self._closed = False

    @property
    def state(self) -> StreamState:
        if self._closed:
            return StreamState.CLOSED
        if len(self._confirmed) == len(self._uids):
            return StreamState.ACKNOWLEDGED
        return StreamState.SUBSCRIBING

    def __iter__(self):
        return self

    def _accept_stream_id(self, identity):
        _identity(identity, "stream_id")
        if self._stream_id is not None and self._stream_id != identity:
            raise MarketStreamError("stream identity changed")
        self._stream_id = identity

    def _acknowledge(self, rows):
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
            return tuple(PriceSubscription(uid, self._confirmed[uid]) for uid in self._uids)
        return None

    def _require_confirmed(self, uid):
        if len(self._confirmed) != len(self._uids) or uid not in self._confirmed:
            raise MarketStreamError("data before complete subscription or unexpected UID")

    def _accept(self, response):
        raise NotImplementedError

    def _ping(self, response):
        ping = response.ping
        self._accept_stream_id(ping.stream_id)
        return PriceStreamPing(_time(ping), ping.stream_id)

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
            raise MarketStreamInterrupted("BUDGET", "stream message budget exhausted; new subscription required")
        except StopIteration:
            self.close()
            raise MarketStreamInterrupted("EOF", "stream ended; new subscription required") from None
        except grpc.RpcError as error:
            self.close()
            code = error.code()
            status = code.name if isinstance(code, grpc.StatusCode) else "UNKNOWN"
            raise MarketStreamInterrupted(status, f"stream interrupted ({status})") from None
        except Exception:
            self.close()
            raise

    def close(self):
        if not self._closed:
            self._closed = True
            self._call.cancel()


class LastPriceStream(_PullStream):
    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscribe_last_price_response":
            subscriptions = self._acknowledge(response.subscribe_last_price_response.last_price_subscriptions)
            return PriceStreamReady(self._stream_id, subscriptions) if subscriptions is not None else None
        if variant == "ping":
            return self._ping(response)
        if variant == "last_price":
            row = response.last_price
            self._require_confirmed(row.instrument_uid)
            if not row.HasField("price"):
                raise MarketStreamError("stream price absent")
            return StreamLastPrice(row.instrument_uid, row.figi, row.ticker, row.class_code,
                                   quotation_to_decimal(row.price), _time(row), int(row.last_price_type))
        raise MarketStreamError("unexpected market stream payload")


class OrderBookStream(_PullStream):
    def __init__(self, call, uids, max_messages, depth, book_type):
        super().__init__(call, uids, max_messages)
        self._depth = depth
        self._book_type = book_type

    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscribe_order_book_response":
            rows = response.subscribe_order_book_response.order_book_subscriptions
            if any(row.depth != self._depth or row.order_book_type != int(self._book_type)
                   for row in rows):
                raise MarketStreamError("order book acknowledgement differs from requested filters")
            subscriptions = self._acknowledge(rows)
            return (BookStreamReady(self._stream_id, subscriptions, self._depth, self._book_type)
                    if subscriptions is not None else None)
        if variant == "ping":
            return self._ping(response)
        if variant != "orderbook":
            raise MarketStreamError("unexpected market stream payload")
        row = response.orderbook
        self._require_confirmed(row.instrument_uid)
        if not row.is_consistent:
            raise MarketStreamError("inconsistent order book; resubscribe before using a new snapshot")
        if row.depth != self._depth or row.order_book_type != int(self._book_type):
            raise MarketStreamError("order book differs from requested filters")
        if len(row.bids) > self._depth or len(row.asks) > self._depth:
            raise MarketStreamError("order book exceeds requested depth")
        def levels(values):
            result = []
            for value in values:
                if not value.HasField("price") or value.quantity < 0:
                    raise MarketStreamError("invalid order book level")
                result.append(OrderBookLevel(quotation_to_decimal(value.price), value.quantity))
            return tuple(result)
        def optional_price(name):
            return quotation_to_decimal(getattr(row, name)) if row.HasField(name) else None
        return StreamOrderBook(row.instrument_uid, row.figi, row.ticker, row.class_code,
                               self._depth, self._book_type, _time(row), levels(row.bids),
                               levels(row.asks), optional_price("limit_up"), optional_price("limit_down"))


@contextmanager
def open_last_price_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                           duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                           max_messages: int = MAX_STREAM_MESSAGES):
    """Open a fixed subscription for one finite RPC lifetime.

    Deadline is a total RPC lifetime, not a ping watchdog. No reconnect, replay
    or guarantee of market freshness. After any end, consumers must treat
    observations as potentially stale. All network activity is opt-in here.
    """
    timeout = _validate_stream(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages)
    request = marketdata_pb2.MarketDataServerSideStreamRequest()
    request.ping_settings.ping_delay_ms = ping_delay_ms
    request.subscribe_last_price_request.subscription_action = 1
    for uid in instrument_uids:
        request.subscribe_last_price_request.instruments.add(instrument_id=uid)
    with _open_stream(settings, request, timeout, LastPriceStream, instrument_uids, max_messages) as stream:
        yield stream



def _validate_stream(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages):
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
    return timeout


@contextmanager
def open_order_book_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                           depth: int = 20, book_type: StreamBookType = StreamBookType.ALL,
                           duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                           max_messages: int = MAX_STREAM_MESSAGES):
    """Fixed order book subscription; inconsistent books terminate the stream."""
    if type(depth) is not int or depth not in (1, 10, 20, 30, 40, 50):
        raise ValueError("unsupported order book depth")
    if not isinstance(book_type, StreamBookType):
        raise ValueError("explicit StreamBookType required")
    timeout = _validate_stream(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages)
    request = marketdata_pb2.MarketDataServerSideStreamRequest()
    request.ping_settings.ping_delay_ms = ping_delay_ms
    request.subscribe_order_book_request.subscription_action = 1
    for uid in instrument_uids:
        request.subscribe_order_book_request.instruments.add(
            instrument_id=uid, depth=depth, order_book_type=int(book_type))
    with _open_stream(settings, request, timeout, OrderBookStream, instrument_uids, max_messages, depth, book_type) as stream:
        yield stream


@contextmanager
def _open_stream(settings, request, timeout, stream_type, *args):
    with _transport.create_channel(options=[("grpc.enable_retries", 0)]) as channel:
        call = marketdata_pb2_grpc.MarketDataStreamServiceStub(channel).MarketDataServerSideStream(
            request, metadata=_transport.get_metadata(settings.token), timeout=timeout)
        try:
            stream = stream_type(call, *args)
        except BaseException:
            call.cancel()
            raise
        try:
            yield stream
        finally:
            stream.close()


class StreamCandleInterval(IntEnum):
    MINUTE = 1
    FIVE_MINUTES = 2
    FIFTEEN_MINUTES = 3
    HOUR = 4
    DAY = 5
    TWO_MINUTES = 6
    THREE_MINUTES = 7
    TEN_MINUTES = 8
    THIRTY_MINUTES = 9
    TWO_HOURS = 10
    FOUR_HOURS = 11
    WEEK = 12
    MONTH = 13


class CandleRequestSource(IntEnum):
    EXCHANGE = 1
    INCLUDE_WEEKEND = 3


class CandleEventSource(IntEnum):
    EXCHANGE = 1
    DEALER_WEEKEND = 2


@dataclass(frozen=True)
class TradeStreamReady:
    stream_id: str
    subscriptions: tuple[PriceSubscription, ...]
    source: TradeSource


@dataclass(frozen=True)
class StreamTrade:
    """Anonymous event: identical events may represent distinct executions."""
    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    price: Decimal
    time: ReportTime
    quantity_lots: int
    direction: int
    source: int


@dataclass(frozen=True)
class CandleStreamReady:
    stream_id: str
    subscriptions: tuple[PriceSubscription, ...]
    interval: StreamCandleInterval
    source: CandleRequestSource
    waiting_close: bool


@dataclass(frozen=True)
class StreamCandle:
    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    interval: StreamCandleInterval
    source: CandleEventSource
    time: ReportTime
    last_trade_time: ReportTime | None
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_lots: int
    volume_buy: int
    volume_sell: int


class TradeStream(_PullStream):
    def __init__(self, call, uids, max_messages, source):
        super().__init__(call, uids, max_messages)
        self._source = source

    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscribe_trades_response":
            ack = response.subscribe_trades_response
            if ack.trade_source != int(self._source) or any(row.with_open_interest for row in ack.trade_subscriptions):
                raise MarketStreamError("trade acknowledgement differs from requested filters")
            subscriptions = self._acknowledge(ack.trade_subscriptions)
            return TradeStreamReady(self._stream_id, subscriptions, self._source) if subscriptions is not None else None
        if variant == "ping":
            return self._ping(response)
        if variant != "trade":
            raise MarketStreamError("unexpected market stream payload")
        row = response.trade
        self._require_confirmed(row.instrument_uid)
        allowed = (1, 2) if self._source is TradeSource.ALL else (int(self._source),)
        if row.trade_source not in allowed:
            raise MarketStreamError("trade source outside requested filter")
        if not row.HasField("price") or row.quantity <= 0:
            raise MarketStreamError("invalid trade price presence or lot count")
        return StreamTrade(row.instrument_uid, row.figi, row.ticker, row.class_code,
                           quotation_to_decimal(row.price), _time(row), row.quantity,
                           int(row.direction), int(row.trade_source))


class CandleStream(_PullStream):
    def __init__(self, call, uids, max_messages, interval, source, waiting_close):
        super().__init__(call, uids, max_messages)
        self._interval = interval
        self._source = source
        self._waiting_close = waiting_close

    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscribe_candles_response":
            rows = response.subscribe_candles_response.candles_subscriptions
            if any(row.interval != int(self._interval)
                   or row.waiting_close != self._waiting_close
                   or not row.HasField("candle_source_type")
                   or row.candle_source_type != int(self._source) for row in rows):
                raise MarketStreamError("candle acknowledgement differs from requested filters")
            subscriptions = self._acknowledge(rows)
            return (CandleStreamReady(self._stream_id, subscriptions, self._interval,
                                      self._source, self._waiting_close)
                    if subscriptions is not None else None)
        if variant == "ping":
            return self._ping(response)
        if variant != "candle":
            raise MarketStreamError("unexpected market stream payload")
        row = response.candle
        self._require_confirmed(row.instrument_uid)
        # Request enum and event enum are different protobuf types. Request 3
        # means include weekends; response 2 means dealer weekend candle.
        allowed = (1, 2) if self._source is CandleRequestSource.INCLUDE_WEEKEND else (1,)
        if row.interval != int(self._interval) or row.candle_source_type not in allowed:
            raise MarketStreamError("candle interval or source outside requested filter")
        names = ("open", "high", "low", "close")
        if not all(row.HasField(name) for name in names):
            raise MarketStreamError("candle OHLC field absent")
        op, hi, lo, cl = (quotation_to_decimal(getattr(row, name)) for name in names)
        if not lo <= min(op, cl) <= max(op, cl) <= hi:
            raise MarketStreamError("inconsistent candle OHLC")
        if min(row.volume, row.volume_buy, row.volume_sell) < 0:
            raise MarketStreamError("invalid candle volume")
        stamp = _time(row)
        last = _time(row, "last_trade_ts") if row.HasField("last_trade_ts") else None
        if last is not None and (last.seconds, last.nanos) < (stamp.seconds, stamp.nanos):
            raise MarketStreamError("candle last trade precedes interval")
        return StreamCandle(row.instrument_uid, row.figi, row.ticker, row.class_code,
                            self._interval, CandleEventSource(row.candle_source_type),
                            stamp, last, op, hi, lo, cl, row.volume, row.volume_buy, row.volume_sell)


@contextmanager
def open_trade_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                      source: TradeSource = TradeSource.ALL, duration_seconds: float = 60.0,
                      ping_delay_ms: int = 5000, max_messages: int = MAX_STREAM_MESSAGES):
    """Fixed anonymous trade stream, no open interest or deduplication."""
    if not isinstance(source, TradeSource):
        raise ValueError("explicit TradeSource required")
    timeout = _validate_stream(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages)
    request = marketdata_pb2.MarketDataServerSideStreamRequest()
    request.ping_settings.ping_delay_ms = ping_delay_ms
    payload = request.subscribe_trades_request
    payload.subscription_action = 1
    payload.trade_source = int(source)
    for uid in instrument_uids:
        payload.instruments.add(instrument_id=uid)
    with _open_stream(settings, request, timeout, TradeStream, instrument_uids, max_messages, source) as stream:
        yield stream


@contextmanager
def open_candle_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                       interval: StreamCandleInterval = StreamCandleInterval.MINUTE,
                       source: CandleRequestSource = CandleRequestSource.EXCHANGE,
                       waiting_close: bool = True, duration_seconds: float = 60.0,
                       ping_delay_ms: int = 5000, max_messages: int = MAX_STREAM_MESSAGES):
    """Fixed candle stream. waiting_close is a request, not finality evidence."""
    if not isinstance(interval, StreamCandleInterval) or not isinstance(source, CandleRequestSource):
        raise ValueError("explicit stream interval and request source required")
    if type(waiting_close) is not bool:
        raise ValueError("waiting_close must be boolean")
    timeout = _validate_stream(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages)
    request = marketdata_pb2.MarketDataServerSideStreamRequest()
    request.ping_settings.ping_delay_ms = ping_delay_ms
    payload = request.subscribe_candles_request
    payload.subscription_action = 1
    payload.waiting_close = waiting_close
    payload.candle_source_type = int(source)
    for uid in instrument_uids:
        payload.instruments.add(instrument_id=uid, interval=int(interval))
    with _open_stream(settings, request, timeout, CandleStream, instrument_uids, max_messages,
                      interval, source, waiting_close) as stream:
        yield stream


@dataclass(frozen=True)
class StatusStreamReady:
    stream_id: str
    subscriptions: tuple[PriceSubscription, ...]


@dataclass(frozen=True)
class StreamTradingStatus:
    """Market observation only; not account or order authorization."""
    instrument_uid: str
    figi: str
    ticker: str
    class_code: str
    time: ReportTime
    trading_status: int
    limit_order_available: bool
    market_order_available: bool


class TradingStatusStream(_PullStream):
    def _accept(self, response):
        variant = response.WhichOneof("payload")
        if variant == "subscribe_info_response":
            subscriptions = self._acknowledge(response.subscribe_info_response.info_subscriptions)
            return StatusStreamReady(self._stream_id, subscriptions) if subscriptions is not None else None
        if variant == "ping":
            return self._ping(response)
        if variant != "trading_status":
            raise MarketStreamError("unexpected market stream payload")
        row = response.trading_status
        self._require_confirmed(row.instrument_uid)
        return StreamTradingStatus(row.instrument_uid, row.figi, row.ticker, row.class_code,
                                   _time(row), int(row.trading_status),
                                   row.limit_order_available_flag, row.market_order_available_flag)


@contextmanager
def open_trading_status_stream(settings: Settings, instrument_uids: tuple[str, ...], *,
                               duration_seconds: float = 60.0, ping_delay_ms: int = 5000,
                               max_messages: int = MAX_STREAM_MESSAGES):
    """Fixed Info subscription, market flags only; no order permission inference."""
    timeout = _validate_stream(settings, instrument_uids, duration_seconds, ping_delay_ms, max_messages)
    request = marketdata_pb2.MarketDataServerSideStreamRequest()
    request.ping_settings.ping_delay_ms = ping_delay_ms
    payload = request.subscribe_info_request
    payload.subscription_action = 1
    for uid in instrument_uids:
        payload.instruments.add(instrument_id=uid)
    with _open_stream(settings, request, timeout, TradingStatusStream,
                      instrument_uids, max_messages) as stream:
        yield stream
