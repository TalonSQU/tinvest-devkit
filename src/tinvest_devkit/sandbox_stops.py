"""Validated basic cash stop intents. Trailing and margin orders are unsupported."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from enum import Enum
from hashlib import sha256
import json

from .offline_execution import MAX_INT64, Side, _account, _encode, _integer, _nanos, _uuid


class StopKind(str, Enum):
    STOP_LIMIT = "STOP_LIMIT"
    STOP_LOSS = "STOP_LOSS"
    TAKE_PROFIT = "TAKE_PROFIT"


class StopExpiry(str, Enum):
    GOOD_TILL_CANCEL = "GOOD_TILL_CANCEL"
    GOOD_TILL_DATE = "GOOD_TILL_DATE"


class StopCommandKind(str, Enum):
    SUBMIT = "SUBMIT_STOP"
    CANCEL = "CANCEL_STOP"


@dataclass(frozen=True, repr=False)
class StopIntent:
    intent_id: str
    request_id: str
    account_id: str
    instrument_uid: str
    side: Side
    quantity_lots: int
    kind: StopKind
    stop_price: Decimal
    expiry: StopExpiry
    expires_at_seconds: int | None = None
    limit_price: Decimal | None = None

    def __post_init__(self):
        _uuid(self.intent_id)
        _uuid(self.request_id)
        _uuid(self.instrument_uid)
        _account(self.account_id)
        if self.intent_id == self.request_id:
            raise ValueError("distinct intent and request IDs required")
        _integer(self.quantity_lots, 1, MAX_INT64, "stop lots")
        if not isinstance(self.side, Side) or not isinstance(self.kind, StopKind):
            raise ValueError("explicit stop side and kind required")
        _nanos(self.stop_price, positive=True)
        if self.kind is StopKind.STOP_LIMIT:
            _nanos(self.limit_price, positive=True)
        elif self.limit_price is not None:
            raise ValueError("only stop-limit supports a limit price")
        if self.expiry is StopExpiry.GOOD_TILL_DATE:
            _integer(self.expires_at_seconds, 1, 253402300799, "stop expiry")
        elif self.expiry is not StopExpiry.GOOD_TILL_CANCEL or self.expires_at_seconds is not None:
            raise ValueError("explicit matching stop expiry required")


@dataclass(frozen=True, repr=False)
class SandboxStopCommand:
    kind: StopCommandKind
    request_id: str
    account_id: str
    target_stop_id: str | None = None
    intent: StopIntent | None = None

    def __post_init__(self):
        if not isinstance(self.kind, StopCommandKind):
            raise ValueError("explicit stop command kind required")
        _uuid(self.request_id)
        _account(self.account_id)
        if self.kind is StopCommandKind.SUBMIT:
            if (self.target_stop_id is not None or type(self.intent) is not StopIntent
                    or self.intent.account_id != self.account_id or self.intent.request_id != self.request_id):
                raise ValueError("matching stop intent required")
        else:
            _account(self.target_stop_id)
            if self.intent is not None:
                raise ValueError("stop cancellation must not contain an intent")

    @property
    def digest(self) -> str:
        data = ["sandbox-stop-command-v1", asdict(self)]
        return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                 default=_encode).encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class SandboxStopTarget:
    account_id: str
    stop_id: str
    active: bool

    def __post_init__(self):
        _account(self.account_id)
        _account(self.stop_id)
        if type(self.active) is not bool:
            raise ValueError("explicit stop activity required")
