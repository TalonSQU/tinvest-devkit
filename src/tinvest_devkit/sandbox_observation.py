"""Pure sandbox order observation checks. No SDK, transport or trading authority.

Only normalized, positively identified broker observations belong here. Missing
observations never establish rejection or cancellation.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .offline_execution import MAX_INT64, OrderIntent, Side, _account, _integer, _uuid


class OrderStatus(str, Enum):
    NEW = "NEW"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


_TERMINAL = frozenset((OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED))


@dataclass(frozen=True, repr=False)
class SandboxObservation:
    account_id: str
    request_id: str
    exchange_order_id: str
    instrument_uid: str
    side: Side
    quantity_lots: int
    filled_lots: int
    status: OrderStatus

    def __post_init__(self):
        _account(self.account_id)
        _uuid(self.request_id)
        _uuid(self.instrument_uid)
        _account(self.exchange_order_id)
        _integer(self.quantity_lots, 1, MAX_INT64, "order lots")
        _integer(self.filled_lots, 0, self.quantity_lots, "filled lots")
        if not isinstance(self.side, Side) or not isinstance(self.status, OrderStatus):
            raise ValueError("explicit side and supported status required")
        if ((self.status in (OrderStatus.NEW, OrderStatus.REJECTED) and self.filled_lots != 0)
                or (self.status is OrderStatus.PARTIAL
                    and not 0 < self.filled_lots < self.quantity_lots)
                or (self.status is OrderStatus.FILLED and self.filled_lots != self.quantity_lots)
                or (self.status is OrderStatus.CANCELLED and self.filled_lots == self.quantity_lots)):
            raise ValueError("inconsistent status and filled quantity")


def reconcile_order(intent: OrderIntent, observed: SandboxObservation | None,
                    previous: SandboxObservation | None = None) -> SandboxObservation | None:
    """Validate a fresh observation against intent and any prior observation.

    None means no fresh evidence. It does not erase the previous observation
    or prove that a command failed. Command acknowledgements are out of scope.
    """
    if type(intent) is not OrderIntent:
        raise ValueError("explicit order intent required")
    for item in (previous, observed):
        if item is None:
            continue
        if type(item) is not SandboxObservation:
            raise ValueError("normalized sandbox observation required")
        if (item.account_id != intent.account_id or item.request_id != intent.request_id
                or item.instrument_uid != intent.instrument_uid or item.side is not intent.side
                or item.quantity_lots != intent.quantity_lots):
            raise ValueError("observation does not match intent")
    if observed is None:
        return None
    if previous is not None:
        if observed.exchange_order_id != previous.exchange_order_id:
            raise ValueError("exchange order ID changed")
        if observed.filled_lots < previous.filled_lots:
            raise ValueError("filled quantity regressed")
        if previous.status in _TERMINAL and observed != previous:
            raise ValueError("terminal observation changed")
    return observed
