"""Bounded offline replay of explicitly available observations."""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json

MAX_EVENTS = 10_000
MAX_PAYLOAD_BYTES = 16 * 1024 * 1024
MAX_NS = 2**63 - 1


class ReplayKind(str, Enum):
    DATA = "DATA"
    GAP = "GAP"


def _ns(value):
    if type(value) is not int or not 0 <= value <= MAX_NS:
        raise ValueError("expected nonnegative int64 nanoseconds")


@dataclass(frozen=True)
class ReplayEvent:
    event_ns: int
    available_ns: int | None
    kind: ReplayKind
    payload: bytes = b""

    def __post_init__(self):
        _ns(self.event_ns)
        if self.available_ns is not None:
            _ns(self.available_ns)
        if type(self.kind) is not ReplayKind or type(self.payload) is not bytes:
            raise ValueError("explicit replay kind and immutable bytes required")
        if len(self.payload) > MAX_PAYLOAD_BYTES or (self.kind is ReplayKind.GAP and self.payload):
            raise ValueError("invalid replay payload")


@dataclass(frozen=True)
class ReplaySlice:
    as_of_ns: int
    events: tuple[ReplayEvent, ...]
    digest: str


def replay_as_of(events: tuple[ReplayEvent, ...], *, as_of_ns: int) -> ReplaySlice:
    """Return only known-available, nonfuture events; ties retain input order.

    Caller supplies trustworthy availability and event timestamps. Unknown
    availability is excluded, never inferred. Explicit gaps remain events.
    No completeness proof, strategy sandbox, or reconstruction of missing data.
    """
    _ns(as_of_ns)
    if type(events) is not tuple or len(events) > MAX_EVENTS:
        raise ValueError("bounded event tuple required")
    total = 0
    visible = []
    for event in events:
        if type(event) is not ReplayEvent:
            raise ValueError("explicit replay event required")
        total += len(event.payload)
        if total > MAX_PAYLOAD_BYTES:
            raise ValueError("replay payload budget exceeded")
        if (event.available_ns is not None and event.available_ns <= as_of_ns
                and event.event_ns <= as_of_ns):
            visible.append(event)
    visible.sort(key=lambda event: max(event.event_ns, event.available_ns))
    digest = sha256()
    digest.update(f"replay-v1:{as_of_ns}\n".encode("ascii"))
    for event in visible:
        header = json.dumps([event.event_ns, event.available_ns, event.kind.value,
                             len(event.payload)], separators=(",", ":"))
        digest.update(header.encode("ascii") + b"\n")
        digest.update(event.payload)
    return ReplaySlice(as_of_ns, tuple(visible), digest.hexdigest())
