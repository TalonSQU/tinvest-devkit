"""Compare private stream events to REST snapshots without asserting gap completeness."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .account_stream import AccountOrderUpdate, AccountStopUpdate
from .order_reads import OrderSnapshot, StopOrderSnapshot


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


def compare_order_event(event: AccountOrderUpdate, snapshot: OrderSnapshot) -> StreamComparison:
    """Compare two observations, which may be from different times.

    The REST account is request context. Equality covers only these fields,
    and never proves that intervening events were delivered.
    """
    if type(event) is not AccountOrderUpdate or type(snapshot) is not OrderSnapshot:
        raise ValueError("explicit order event and REST snapshot required")
    identities = (("account", event.account_id, snapshot.requested_account_id),
                  ("instrument", event.instrument_uid, snapshot.instrument_uid),
                  ("direction", event.direction, snapshot.direction))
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
    fields = (("status", event.status or None, snapshot.status or None),
              ("lots_requested", event.lots_requested or None, snapshot.lots_requested or None),
              ("lots_executed", event.lots_executed, snapshot.lots_executed))
    return _compare(fields, missing)


def compare_stop_event(event: AccountStopUpdate, snapshot: StopOrderSnapshot) -> StreamComparison:
    """Compare a stop event with a REST stop row, retaining separate stop IDs."""
    if type(event) is not AccountStopUpdate or type(snapshot) is not StopOrderSnapshot:
        raise ValueError("explicit stop event and REST snapshot required")
    identities = (("account", event.account_id, snapshot.requested_account_id),
                  ("stop_id", event.stop_order_id, snapshot.stop_order_id),
                  ("instrument", event.instrument_uid, snapshot.instrument_uid),
                  ("direction", event.direction, snapshot.direction))
    if any(a and b and a != b for _, a, b in identities):
        return StreamComparison(ComparisonStatus.IDENTITY_CONFLICT)
    missing = [name for name, a, b in identities if not a or not b]
    # Stream order_type is the child exchange OrderType (LIMIT=1, MARKET=2).
    # REST order_type is StopOrderType. Its exchange_order_type uses a different enum.
    child_type = {1: "LIMIT", 2: "MARKET"}.get(event.order_type)
    rest_child_type = {1: "MARKET", 2: "LIMIT"}.get(snapshot.exchange_order_type)
    return _compare((("status", event.status or None, snapshot.status or None),
                     ("child_order_type", child_type, rest_child_type)), missing)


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
