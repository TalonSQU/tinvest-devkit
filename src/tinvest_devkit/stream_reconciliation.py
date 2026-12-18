"""Compare private stream events to REST snapshots without asserting gap completeness."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timezone
from enum import Enum

from .account_stream import AccountOrderUpdate, AccountStopUpdate, AccountTrades
from .order_reads import OrderSnapshot, StopOrderSnapshot
from .offline_execution import CashInstrument


class ComparisonStatus(str, Enum):
    EQUAL_OBSERVED_FIELDS = "EQUAL_OBSERVED_FIELDS"
    DIFFERENT_OBSERVED_FIELDS = "DIFFERENT_OBSERVED_FIELDS"
    INSUFFICIENT_FIELDS = "INSUFFICIENT_FIELDS"
    IDENTITY_CONFLICT = "IDENTITY_CONFLICT"


@dataclass(frozen=True)
class StreamComparison:
    status: ComparisonStatus
    different_fields: tuple[str, ...] = ()
    unavailable_fields: tuple[str, ...] = ()


def _known(value, allowed):
    return value if value in allowed else None


def compare_order_event(event: AccountOrderUpdate, snapshot: OrderSnapshot) -> StreamComparison:
    """Compare two observations, which may be from different times.

    The REST account is request context. Equality covers only these fields,
    and never proves that intervening events were delivered.
    """
    if type(event) is not AccountOrderUpdate or type(snapshot) is not OrderSnapshot:
        raise ValueError("explicit order event and REST snapshot required")
    identities = (("account", event.account_id, snapshot.requested_account_id),
                  ("instrument", event.instrument_uid, snapshot.instrument_uid),
                  ("direction", _known(event.direction, (1, 2)), _known(snapshot.direction, (1, 2))))
    if any(a and b and a != b for _, a, b in identities):
        return StreamComparison(ComparisonStatus.IDENTITY_CONFLICT)
    missing = [name for name, a, b in identities if not a or not b]
    request_match = bool(event.order_request_id and snapshot.request_id
                         and event.order_request_id == snapshot.request_id)
    if event.order_request_id and snapshot.request_id and not request_match:
        return StreamComparison(ComparisonStatus.IDENTITY_CONFLICT)
    exchange_match = bool(event.reported_order_id and snapshot.exchange_order_id
                          and event.reported_order_id == snapshot.exchange_order_id)
    if not exchange_match:
        # The first stream event may carry a broker-internal order ID.
        # Without a matching request ID, the rows cannot be correlated safely.
        if not request_match:
            return StreamComparison(ComparisonStatus.INSUFFICIENT_FIELDS,
                                    unavailable_fields=("exchange_id", "request_id"))
        missing.append("exchange_id")
    if not request_match:
        missing.append("request_id")
    fields = (("status", _known(event.status, range(1, 6)), _known(snapshot.status, range(1, 6))),
              ("lots_requested", event.lots_requested or None, snapshot.lots_requested or None),
              ("lots_executed", event.lots_executed, snapshot.lots_executed))
    return _compare(fields, missing)


def compare_stop_event(event: AccountStopUpdate, snapshot: StopOrderSnapshot, *,
                       comparable_prices: bool = False, comparable_creation_time: bool = False) -> StreamComparison:
    """Compare stop observations; optional fields require caller-confirmed semantics."""
    if type(comparable_prices) is not bool or type(comparable_creation_time) is not bool:
        raise ValueError("explicit comparison flags required")
    if type(event) is not AccountStopUpdate or type(snapshot) is not StopOrderSnapshot:
        raise ValueError("explicit stop event and REST snapshot required")
    identities = (("account", event.account_id, snapshot.requested_account_id),
                  ("stop_id", event.stop_order_id, snapshot.stop_order_id),
                  ("instrument", event.instrument_uid, snapshot.instrument_uid),
                  ("direction", _known(event.direction, (1, 2)), _known(snapshot.direction, (1, 2))))
    if any(a and b and a != b for _, a, b in identities):
        return StreamComparison(ComparisonStatus.IDENTITY_CONFLICT)
    missing = [name for name, a, b in identities if not a or not b]
    # Stream order_type is the child exchange OrderType (LIMIT=1, MARKET=2).
    # REST order_type is StopOrderType. Its exchange_order_type uses a different enum.
    child_type = {1: "LIMIT", 2: "MARKET"}.get(event.order_type)
    rest_child_type = {1: "MARKET", 2: "LIMIT"}.get(snapshot.exchange_order_type)
    fields = [("status", _known(event.status, range(2, 6)), _known(snapshot.status, range(2, 6))),
              ("child_order_type", child_type, rest_child_type)]
    if comparable_prices:
        for name in ("price", "stop_price"):
            left, right = getattr(event, name), getattr(snapshot, name)
            if snapshot.missing_message_fields is None or name in snapshot.missing_message_fields:
                right = None
            def money(value):
                if (value is None or not isinstance(value.value, Decimal)
                        or not value.value.is_finite() or not value.currency):
                    return None
                return value.value, value.currency
            fields.append((name, money(left), money(right)))
    if comparable_creation_time:
        stamp, nanos = snapshot.create_date, snapshot.create_date_nanos
        right = None
        if (snapshot.missing_message_fields is not None
                and "create_date" not in snapshot.missing_message_fields
                and stamp is not None and stamp.utcoffset() is not None
                and type(nanos) is int and 0 <= nanos < 1000000000
                and stamp.microsecond == nanos // 1000):
            delta = stamp.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
            right = (delta.days * 86400 + delta.seconds, nanos)
        left = None if event.created_at is None else (event.created_at.seconds, event.created_at.nanos)
        fields.append(("creation_time", left, right))
    return _compare(fields, missing)


def _compare(fields, missing):
    different = []
    for name, left, right in fields:
        if left is None or right is None:
            missing.append(name)
        elif left != right:
            different.append(name)
    if different:
        status = ComparisonStatus.DIFFERENT_OBSERVED_FIELDS
    elif missing:
        status = ComparisonStatus.INSUFFICIENT_FIELDS
    else:
        status = ComparisonStatus.EQUAL_OBSERVED_FIELDS
    return StreamComparison(status, tuple(different), tuple(missing))

@dataclass(frozen=True)
class TradeEvidence:
    trade_id: str | None
    comparison: StreamComparison


@dataclass(frozen=True)
class TradeStreamComparison:
    status: ComparisonStatus
    trades: tuple[TradeEvidence, ...]
    unavailable_fields: tuple[str, ...] = ()


def compare_trade_event(event: AccountTrades, snapshot: OrderSnapshot,
                        instrument: CashInstrument) -> TradeStreamComparison:
    """Compare only trades present in the supplied event, using explicit cash lot size.

    Stream quantities are pieces and REST stages are lots. A trade stream order
    ID may be a trading-instruction ID, so a mismatch cannot prove a conflict.
    No absence or equality proves complete delivery across a gap.
    """
    if (type(event) is not AccountTrades or type(snapshot) is not OrderSnapshot
            or type(instrument) is not CashInstrument):
        raise ValueError("explicit trade event, order snapshot and cash terms required")
    if len(event.trades) > 10_000 or len(snapshot.fills) > 10_000:
        raise ValueError("trade comparison exceeds local budget")
    identities = ((event.account_id, snapshot.requested_account_id),
                  (event.instrument_uid, snapshot.instrument_uid),
                  (event.instrument_uid, instrument.instrument_uid),
                  (_known(event.direction, (1, 2)), _known(snapshot.direction, (1, 2))))
    if any(a and b and a != b for a, b in identities):
        return TradeStreamComparison(ComparisonStatus.IDENTITY_CONFLICT, ())
    missing = []
    if any(not a or not b for a, b in identities):
        missing.append("identity")
    if not event.reported_order_id or event.reported_order_id != snapshot.exchange_order_id:
        missing.append("exchange_order_id")
    stream_ids = [trade.trade_id for trade in event.trades if trade.trade_id]
    rest_ids = [fill.trade_id for fill in snapshot.fills if fill.trade_id]
    if len(set(stream_ids)) != len(stream_ids) or len(set(rest_ids)) != len(rest_ids):
        return TradeStreamComparison(ComparisonStatus.IDENTITY_CONFLICT, (), ("duplicate_trade_id",))
    by_id = {fill.trade_id: fill for fill in snapshot.fills if fill.trade_id}
    results = []
    for trade in event.trades:
        fill = by_id.get(trade.trade_id) if trade.trade_id else None
        if fill is None:
            results.append(TradeEvidence(trade.trade_id or None,
                StreamComparison(ComparisonStatus.INSUFFICIENT_FIELDS,
                                 unavailable_fields=("rest_trade",))))
            continue
        price = trade.price if isinstance(trade.price, Decimal) and trade.price.is_finite() else None
        rest_price = fill.price.value if fill.price and isinstance(fill.price.value, Decimal) and fill.price.value.is_finite() else None
        fields = [("quantity_pieces", trade.quantity_pieces if trade.quantity_pieces > 0 else None,
                   fill.quantity_lots * instrument.lot_size if fill.quantity_lots > 0 else None)]
        currency = fill.price.currency if fill.price else None
        if fill.missing_message_fields is None or "price" in fill.missing_message_fields:
            rest_price = None
            currency = None
        if not currency or currency != instrument.currency:
            fields.append(("currency", instrument.currency, currency or None))
            price = None
        fields.append(("price_per_piece", price, rest_price))
        results.append(TradeEvidence(trade.trade_id, _compare(fields, [])))
    if not results:
        missing.append("stream_trades")
    if any(row.comparison.status is ComparisonStatus.DIFFERENT_OBSERVED_FIELDS for row in results):
        status = ComparisonStatus.DIFFERENT_OBSERVED_FIELDS
    elif missing or any(row.comparison.status is ComparisonStatus.INSUFFICIENT_FIELDS for row in results):
        status = ComparisonStatus.INSUFFICIENT_FIELDS
    else:
        status = ComparisonStatus.EQUAL_OBSERVED_FIELDS
    return TradeStreamComparison(status, tuple(results), tuple(missing))
