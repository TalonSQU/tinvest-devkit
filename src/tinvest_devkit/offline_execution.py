"""Pure offline cash-share/ETF order model. No SDK, transport, or live execution.

The caller supplies instrument terms, exchange-book observation, limits and
evaluation time. A confirmation binds these inputs, not a broker permission.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from enum import Enum
from hashlib import sha256
import json
import re
from threading import Lock
from uuid import UUID

NANO = 1_000_000_000
MAX_INT64 = 2**63 - 1
MAX_QUOTE = MAX_INT64 * NANO + NANO - 1


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"invalid {label}")
    return value


def _uuid(value):
    try:
        if not isinstance(value, str) or str(UUID(value)) != value or UUID(value).int == 0:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ValueError("canonical nonzero UUID required") from None


def _account(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 256
            or any(not c.isprintable() or c.isspace() for c in value)):
        raise ValueError("explicit account ID required")


def _currency(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z]{3}", value):
        raise ValueError("explicit lowercase currency code required")


def _nanos(value, *, positive=False):
    """Integer conversion independent of the ambient Decimal context."""
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("finite Decimal required")
    sign, digits, exponent = value.as_tuple()
    if sign or len(digits) > 28 or not -9 <= exponent <= 18:
        raise ValueError("unsupported nonnegative nine-place decimal")
    number = 0
    for digit in digits:
        number = number * 10 + digit
    number *= 10 ** (exponent + 9)
    if not int(positive) <= number <= MAX_QUOTE:
        raise ValueError("decimal outside quotation range")
    return number


def _decimal(value):
    return Decimal((0, tuple(int(digit) for digit in str(value)), -9))


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class Kind(str, Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"


class TimeInForce(str, Enum):
    DAY = "DAY"
    FILL_AND_KILL = "FILL_AND_KILL"
    FILL_OR_KILL = "FILL_OR_KILL"


class CashAsset(str, Enum):
    SHARE = "SHARE"
    ETF = "ETF"


@dataclass(frozen=True, repr=False)
class OrderIntent:
    intent_id: str
    request_id: str
    account_id: str
    instrument_uid: str
    side: Side
    kind: Kind
    quantity_lots: int
    limit_price: Decimal | None = None
    time_in_force: TimeInForce | None = None

    def __post_init__(self):
        _uuid(self.intent_id)
        _uuid(self.request_id)
        _uuid(self.instrument_uid)
        if self.intent_id == self.request_id:
            raise ValueError("intent and request ID must be distinct")
        _account(self.account_id)
        _integer(self.quantity_lots, 1, MAX_INT64, "lot quantity")
        if not isinstance(self.side, Side) or not isinstance(self.kind, Kind):
            raise ValueError("explicit order side and kind required")
        if self.kind is Kind.LIMIT:
            _nanos(self.limit_price, positive=True)
            if not isinstance(self.time_in_force, TimeInForce):
                raise ValueError("explicit limit time in force required")
        elif self.limit_price is not None or self.time_in_force is not None:
            raise ValueError("market intent must not contain limit price or time in force")


@dataclass(frozen=True)
class CashInstrument:
    instrument_uid: str
    asset: CashAsset
    currency: str
    lot_size: int
    tick_size: Decimal

    def __post_init__(self):
        _uuid(self.instrument_uid)
        if not isinstance(self.asset, CashAsset):
            raise ValueError("only explicit cash share/ETF terms supported")
        _currency(self.currency)
        _integer(self.lot_size, 1, 2**31 - 1, "lot size")
        _nanos(self.tick_size, positive=True)


@dataclass(frozen=True)
class BookLevel:
    price: Decimal
    quantity_lots: int

    def __post_init__(self):
        _nanos(self.price, positive=True)
        _integer(self.quantity_lots, 1, MAX_INT64, "book lot quantity")


@dataclass(frozen=True)
class ExchangeBook:
    """Caller-supplied exchange-only cash book; never a live health assertion."""
    instrument_uid: str
    currency: str
    market_time_ns: int
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]

    def __post_init__(self):
        _uuid(self.instrument_uid)
        _currency(self.currency)
        _integer(self.market_time_ns, 0, MAX_INT64, "market timestamp")
        for levels, ascending in ((self.bids, False), (self.asks, True)):
            if (not isinstance(levels, tuple) or len(levels) > 50
                    or any(type(level) is not BookLevel for level in levels)):
                raise ValueError("invalid bounded exchange book levels")
            prices = [_nanos(level.price, positive=True) for level in levels]
            if any((a >= b if ascending else a <= b) for a, b in zip(prices, prices[1:])):
                raise ValueError("book levels must be strictly price sorted")
        if self.bids and self.asks and self.bids[0].price >= self.asks[0].price:
            raise ValueError("crossed or locked book not supported")


@dataclass(frozen=True, repr=False)
class RiskLimits:
    account_id: str
    instrument_uid: str
    currency: str
    max_order_lots: int
    max_order_gross: Decimal
    cash_available: Decimal
    long_lots_available: int
    fee_reserve: Decimal
    max_age_ns: int
    enabled: bool = False

    def __post_init__(self):
        _account(self.account_id)
        _uuid(self.instrument_uid)
        _currency(self.currency)
        _integer(self.max_order_lots, 1, MAX_INT64, "maximum lots")
        _integer(self.long_lots_available, 0, MAX_INT64, "available long lots")
        _integer(self.max_age_ns, 1, MAX_INT64, "maximum snapshot age")
        _nanos(self.max_order_gross, positive=True)
        _nanos(self.cash_available)
        _nanos(self.fee_reserve)
        if type(self.enabled) is not bool:
            raise ValueError("explicit boolean simulation enable flag required")


class Outcome(str, Enum):
    FULL = "FULL"
    PARTIAL = "PARTIAL"
    NO_FILL = "NO_FILL"
    REJECTED = "REJECTED"


class Remainder(str, Enum):
    NONE = "NONE"
    RESTING_NOT_MODELED = "RESTING_NOT_MODELED"
    CANCELLED_IN_MODEL = "CANCELLED_IN_MODEL"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class SimulatedFill:
    price_per_piece: Decimal
    quantity_lots: int
    quantity_pieces: int
    gross: Decimal


@dataclass(frozen=True, repr=False)
class SimulationPreview:
    digest: str
    outcome: Outcome
    reason: str | None
    currency: str
    fills: tuple[SimulatedFill, ...]
    filled_lots: int
    remaining_lots: int
    gross: Decimal
    checked_order_gross: Decimal | None
    fee_reserve: Decimal
    remainder: Remainder


def _encode(value):
    if isinstance(value, Decimal):
        return _nanos(value)
    raise TypeError("unsupported simulation input")


def _digest(intent, instrument, book, limits, as_of_ns):
    # Versioned, canonical input digest; not a signature or authorization.
    data = ["offline-cash-v1", as_of_ns, asdict(intent), asdict(instrument), asdict(book), asdict(limits)]
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), default=_encode).encode()).hexdigest()


def preview_order(intent: OrderIntent, instrument: CashInstrument, book: ExchangeBook,
                  limits: RiskLimits, *, as_of_ns: int) -> SimulationPreview:
    """Deterministic visible-liquidity model, not an execution prediction."""
    if (type(intent) is not OrderIntent or type(instrument) is not CashInstrument
            or type(book) is not ExchangeBook or type(limits) is not RiskLimits):
        raise ValueError("explicit validated simulation inputs required")
    _integer(as_of_ns, 0, MAX_INT64, "evaluation timestamp")
    digest = _digest(intent, instrument, book, limits, as_of_ns)
    def reject(reason, checked=None):
        return SimulationPreview(digest, Outcome.REJECTED, reason, instrument.currency, (), 0,
                                 intent.quantity_lots, _decimal(0),
                                 _decimal(checked) if checked is not None else None,
                                 limits.fee_reserve, Remainder.REJECTED)
    if (intent.instrument_uid != instrument.instrument_uid or book.instrument_uid != instrument.instrument_uid
            or limits.instrument_uid != instrument.instrument_uid or limits.account_id != intent.account_id
            or limits.currency != instrument.currency or book.currency != instrument.currency):
        return reject("SCOPE_MISMATCH")
    if not limits.enabled:
        return reject("DISABLED")
    age = as_of_ns - book.market_time_ns
    if not 0 <= age <= limits.max_age_ns:
        return reject("BOOK_AGE")
    if intent.quantity_lots > limits.max_order_lots:
        return reject("LOT_LIMIT")
    tick = _nanos(instrument.tick_size, positive=True)
    limit = _nanos(intent.limit_price, positive=True) if intent.kind is Kind.LIMIT else None
    if (limit is not None and limit % tick
            or any(_nanos(level.price) % tick for level in (*book.bids, *book.asks))):
        return reject("PRICE_TICK")
    if intent.side is Side.SELL and intent.quantity_lots > limits.long_lots_available:
        return reject("NO_SHORT")
    levels = book.asks if intent.side is Side.BUY else book.bids
    remaining, gross, fills = intent.quantity_lots, 0, []
    for level in levels:
        quote = _nanos(level.price)
        if limit is not None and (quote > limit if intent.side is Side.BUY else quote < limit):
            break
        quantity = min(remaining, level.quantity_lots)
        pieces = quantity * instrument.lot_size
        amount = quote * pieces
        gross += amount
        fills.append(SimulatedFill(level.price, quantity, pieces, _decimal(amount)))
        remaining -= quantity
        if not remaining:
            break
    if intent.kind is Kind.MARKET and remaining:
        # No risk estimate for the unseen remainder, do not claim a partial fill.
        return reject("INSUFFICIENT_VISIBLE_LIQUIDITY")
    # Limit order risk must cover the entire requested amount at its limit;
    # for sells the visible gross can exceed that lower limit, so use max.
    checked = gross if limit is None else max(gross, limit * intent.quantity_lots * instrument.lot_size)
    if checked > _nanos(limits.max_order_gross):
        return reject("GROSS_LIMIT", checked)
    if intent.side is Side.BUY and checked + _nanos(limits.fee_reserve) > _nanos(limits.cash_available):
        return reject("CASH_LIMIT", checked)
    if intent.time_in_force is TimeInForce.FILL_OR_KILL and remaining:
        remaining, gross, fills = intent.quantity_lots, 0, []
    filled = intent.quantity_lots - remaining
    outcome = Outcome.FULL if not remaining else Outcome.PARTIAL if filled else Outcome.NO_FILL
    remainder = (Remainder.NONE if not remaining else
                 Remainder.RESTING_NOT_MODELED if intent.time_in_force is TimeInForce.DAY else
                 Remainder.CANCELLED_IN_MODEL)
    return SimulationPreview(digest, outcome, None, instrument.currency, tuple(fills), filled, remaining,
                             _decimal(gross), _decimal(checked), limits.fee_reserve, remainder)


@dataclass(frozen=True, repr=False)
class SimulationRecord:
    intent_id: str
    request_id: str
    preview: SimulationPreview


class OfflineSimulator:
    """Bounded in-memory audit, not a portfolio ledger or persisted idempotency."""
    def __init__(self, *, max_records: int = 1000):
        self._max_records = _integer(max_records, 1, 10000, "simulation record budget")
        self._requests = {}
        self._intents = {}
        self._lock = Lock()

    @property
    def records(self) -> tuple[SimulationRecord, ...]:
        with self._lock:
            return tuple(self._requests.values())

    def confirm(self, intent, instrument, book, limits, *, as_of_ns, approved_digest):
        """Recompute and bind exact preview; same request/inputs return same record."""
        preview = preview_order(intent, instrument, book, limits, as_of_ns=as_of_ns)
        if type(approved_digest) is not str or approved_digest != preview.digest:
            raise ValueError("confirmation does not match exact simulation inputs")
        with self._lock:
            previous = self._requests.get(intent.request_id)
            if previous is not None:
                if previous.preview.digest != preview.digest:
                    raise ValueError("request ID reused with different simulation inputs")
                return previous
            if intent.intent_id in self._intents:
                raise ValueError("intent ID reused with a different request")
            if preview.outcome is Outcome.REJECTED:
                raise ValueError("rejected simulation cannot be confirmed")
            if len(self._requests) >= self._max_records:
                raise ValueError("simulation audit budget exhausted")
            record = SimulationRecord(intent.intent_id, intent.request_id, preview)
            self._requests[intent.request_id] = record
            self._intents[intent.intent_id] = intent.request_id
            return record
