"""Explicit sandbox-only unary adapter. No production endpoint or automatic retries."""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
from importlib.resources import files
import math
import time

import grpc
from t_tech.invest.grpc import common_pb2, orders_pb2, sandbox_pb2_grpc, stoporders_pb2

from .offline_execution import Kind, NANO, OrderIntent, Side, TimeInForce, _account, _integer, _nanos, _uuid
from .order_reads import OrderIdKind
from .sandbox_command_journal import CommandKind, CommandState, SandboxCommand
from .sandbox_observation import OrderStatus, SandboxObservation, reconcile_order
from .sandbox_stops import (SandboxStopCommand, SandboxStopTarget, StopCommandKind,
                            StopExpiry, StopKind)

_SANDBOX_TARGET = "sandbox-invest-public-api.tbank.ru:443"


class SandboxOutcomeUnknown(RuntimeError):
    """The command may have reached the sandbox. Reconcile before any further action."""


def _timeout(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError("finite positive timeout required")
    try:
        valid = math.isfinite(value) and value > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("finite positive timeout required")
    return float(value)


def _quotation(price):
    units, nano = divmod(_nanos(price, positive=True), NANO)
    return common_pb2.Quotation(units=units, nano=nano)


def _request(command, target):
    if command.kind is CommandKind.SUBMIT:
        intent = command.intent
        fields = dict(account_id=command.account_id, order_id=command.request_id,
                      instrument_id=intent.instrument_uid, quantity=intent.quantity_lots,
                      direction=1 if intent.side is Side.BUY else 2,
                      order_type=1 if intent.kind is Kind.LIMIT else 2, price_type=2)
        if intent.kind is Kind.LIMIT:
            fields["price"] = _quotation(intent.limit_price)
            fields["time_in_force"] = {TimeInForce.DAY: 1, TimeInForce.FILL_AND_KILL: 2,
                                       TimeInForce.FILL_OR_KILL: 3}[intent.time_in_force]
        return orders_pb2.PostOrderRequest(**fields)
    if command.kind is CommandKind.CANCEL:
        return orders_pb2.CancelOrderRequest(account_id=command.account_id,
                                             order_id=command.target_exchange_id, order_id_type=1)
    return orders_pb2.ReplaceOrderRequest(
        account_id=command.account_id, order_id=command.target_exchange_id, order_id_type=1,
        idempotency_key=command.request_id, quantity=command.intent.quantity_lots,
        price=_quotation(command.intent.limit_price), price_type=2)


class _SandboxClient:
    def __init__(self, stub, metadata, timeout):
        self._stub = stub
        self._metadata = metadata
        self._timeout = _timeout(timeout)

    def execute(self, command: SandboxCommand, journal, *, approved_digest: str,
                target: SandboxObservation | None = None,
                original: OrderIntent | None = None):
        """Dispatch once after explicit command confirmation and durable claim.

        Caller supplies independently verified target evidence for cancel/replace.
        A successful response acknowledges the command, not the order's final state.
        """
        if type(command) is not SandboxCommand or type(approved_digest) is not str:
            raise ValueError("explicit command and confirmation required")
        if approved_digest != command.digest:
            raise ValueError("command confirmation mismatch")
        if command.kind is CommandKind.SUBMIT:
            if target is not None or original is not None:
                raise ValueError("submit must not have a target")
        else:
            if (type(target) is not SandboxObservation or target.account_id != command.account_id
                    or target.exchange_order_id != command.target_exchange_id
                    or target.status not in (OrderStatus.NEW, OrderStatus.PARTIAL)):
                raise ValueError("active matching target observation required")
            if command.kind is CommandKind.REPLACE:
                reconcile_order(original, target)
                new = command.intent
                if (original.kind is not Kind.LIMIT or new.kind is not Kind.LIMIT
                        or original.time_in_force is not TimeInForce.DAY
                        or new.time_in_force is not TimeInForce.DAY
                        or target.filled_lots != 0
                        or new.instrument_uid != original.instrument_uid or new.side is not original.side
                        or new.request_id == original.request_id or new.intent_id == original.intent_id):
                    raise ValueError("replace requires an unfilled matching DAY limit order and new identity")
            elif original is not None:
                raise ValueError("cancel must not contain a replacement intent")
        request = _request(command, target)
        journal.prepare(command)
        if not journal.claim(command):
            raise SandboxOutcomeUnknown("command already claimed; inspect journal and reconcile")
        try:
            method = {CommandKind.SUBMIT: self._stub.PostSandboxOrder,
                      CommandKind.CANCEL: self._stub.CancelSandboxOrder,
                      CommandKind.REPLACE: self._stub.ReplaceSandboxOrder}[command.kind]
            response = method(request, timeout=self._timeout, metadata=self._metadata)
            if command.kind is CommandKind.CANCEL:
                if not response.HasField("time"):
                    raise ValueError("missing cancellation time")
            elif not response.order_id or response.order_request_id != command.request_id:
                raise ValueError("unmatched command response")
            evidence = sha256(response.SerializeToString(deterministic=True)).hexdigest()
            journal.record_result(command, CommandState.ACKNOWLEDGED, evidence_digest=evidence)
            return response
        except Exception:
            # Even a timeout or malformed response may follow a successful mutation.
            try:
                journal.record_result(command, CommandState.UNKNOWN)
            except Exception:
                pass  # The committed DISPATCHED state still prevents another claim.
            raise SandboxOutcomeUnknown("sandbox command outcome requires reconciliation") from None

    def execute_stop(self, command: SandboxStopCommand, journal, *, approved_digest: str,
                     target: SandboxStopTarget | None = None):
        """Submit or cancel a basic stop once. Unknown outcomes require manual reconciliation."""
        if type(command) is not SandboxStopCommand or type(approved_digest) is not str:
            raise ValueError("explicit stop command and confirmation required")
        if approved_digest != command.digest:
            raise ValueError("stop command confirmation mismatch")
        if command.kind is StopCommandKind.SUBMIT:
            if target is not None:
                raise ValueError("stop submit must not have a target")
            intent = command.intent
            if intent.expiry is StopExpiry.GOOD_TILL_DATE and intent.expires_at_seconds <= time.time():
                raise ValueError("stop expiry must be in the future")
            fields = dict(account_id=command.account_id, order_id=command.request_id,
                          instrument_id=intent.instrument_uid, quantity=intent.quantity_lots,
                          direction=1 if intent.side is Side.BUY else 2,
                          stop_price=_quotation(intent.stop_price), price_type=2,
                          expiration_type=1 if intent.expiry is StopExpiry.GOOD_TILL_CANCEL else 2,
                          stop_order_type={StopKind.TAKE_PROFIT: 1, StopKind.STOP_LOSS: 2,
                                           StopKind.STOP_LIMIT: 3}[intent.kind])
            if intent.expires_at_seconds is not None:
                from google.protobuf.timestamp_pb2 import Timestamp
                fields["expire_date"] = Timestamp(seconds=intent.expires_at_seconds)
            if intent.kind is StopKind.STOP_LIMIT:
                fields["price"] = _quotation(intent.limit_price)
            elif intent.kind is StopKind.TAKE_PROFIT:
                fields["take_profit_type"] = 1
                fields["exchange_order_type"] = 1
            request = stoporders_pb2.PostStopOrderRequest(**fields)
        else:
            if (type(target) is not SandboxStopTarget or not target.active
                    or target.account_id != command.account_id or target.stop_id != command.target_stop_id):
                raise ValueError("active matching stop target required")
            request = stoporders_pb2.CancelStopOrderRequest(account_id=command.account_id,
                                                            stop_order_id=command.target_stop_id)
        journal.prepare(command)
        if not journal.claim(command):
            raise SandboxOutcomeUnknown("stop command already claimed; inspect journal and reconcile")
        try:
            if command.kind is StopCommandKind.SUBMIT:
                response = self._stub.PostSandboxStopOrder(request, timeout=self._timeout, metadata=self._metadata)
                if not response.stop_order_id or response.order_request_id != command.request_id:
                    raise ValueError("unmatched stop response")
            else:
                response = self._stub.CancelSandboxStopOrder(request, timeout=self._timeout, metadata=self._metadata)
                if not response.HasField("time"):
                    raise ValueError("missing stop cancellation time")
            evidence = sha256(response.SerializeToString(deterministic=True)).hexdigest()
            journal.record_result(command, CommandState.ACKNOWLEDGED, evidence_digest=evidence)
            return response
        except Exception:
            try:
                journal.record_result(command, CommandState.UNKNOWN)
            except Exception:
                pass
            raise SandboxOutcomeUnknown("sandbox stop outcome requires reconciliation") from None

    @staticmethod
    def active_stop_target(account_id: str, row) -> SandboxStopTarget:
        """Map an active row from this account's sandbox stop-order response."""
        if type(row) is not stoporders_pb2.StopOrder or row.status != 2:
            raise ValueError("active stop order row required")
        return SandboxStopTarget(account_id, row.stop_order_id, True)

    def get_stop_orders(self, account_id: str, *, status: int,
                        from_seconds: int | None = None, to_seconds: int | None = None):
        """Return the raw response for an explicit SDK status.

        Stop IDs and child order IDs differ. An absent row does not prove rejection.
        """
        _account(account_id)
        if type(status) is not int or status not in (1, 2, 3, 4, 5):
            raise ValueError("explicit supported stop status required")
        fields = dict(account_id=account_id, status=status)
        if from_seconds is None and to_seconds is None:
            if status != 2:
                raise ValueError("historical stop queries require an explicit time window")
        else:
            from google.protobuf.timestamp_pb2 import Timestamp
            _integer(from_seconds, 1, 253402300799, "stop query start")
            _integer(to_seconds, 1, 253402300799, "stop query end")
            if not 0 < to_seconds - from_seconds <= 31 * 86400:
                raise ValueError("stop query window must be positive and at most 31 days")
            fields["from"] = Timestamp(seconds=from_seconds)
            fields["to"] = Timestamp(seconds=to_seconds)
        request = stoporders_pb2.GetStopOrdersRequest(**fields)
        try:
            return self._stub.GetSandboxStopOrders(request, timeout=self._timeout, metadata=self._metadata)
        except Exception:
            raise RuntimeError("sandbox stop orders unavailable") from None

    def get_order_state(self, account_id: str, order_id: str, *, id_kind: OrderIdKind):
        _account(account_id)
        if not isinstance(id_kind, OrderIdKind):
            raise ValueError("explicit order ID kind required")
        if id_kind is OrderIdKind.REQUEST:
            _uuid(order_id)
        else:
            _account(order_id)
        request = orders_pb2.GetOrderStateRequest(account_id=account_id, order_id=order_id,
                                                  price_type=2, order_id_type=int(id_kind))
        try:
            response = self._stub.GetSandboxOrderState(request, timeout=self._timeout,
                                                       metadata=self._metadata)
        except Exception:
            raise RuntimeError("sandbox order state unavailable") from None
        if ((id_kind is OrderIdKind.REQUEST and response.order_request_id != order_id)
                or (id_kind is OrderIdKind.EXCHANGE and response.order_id != order_id)):
            raise ValueError("sandbox order identity mismatch")
        statuses = {1: OrderStatus.FILLED, 2: OrderStatus.REJECTED, 3: OrderStatus.CANCELLED,
                    4: OrderStatus.NEW, 5: OrderStatus.PARTIAL}
        sides = {1: Side.BUY, 2: Side.SELL}
        if response.execution_report_status not in statuses or response.direction not in sides:
            raise ValueError("unsupported sandbox order status or direction")
        return SandboxObservation(account_id, response.order_request_id, response.order_id,
                                  response.instrument_uid, sides[response.direction],
                                  response.lots_requested, response.lots_executed,
                                  statuses[response.execution_report_status])


@contextmanager
def open_sandbox_client(*, token: str, enabled: bool = False, timeout: float = 10.0):
    """Explicit opt-in only. TLS verifies the fixed sandbox endpoint."""
    if enabled is not True:
        raise ValueError("sandbox access must be explicitly enabled")
    if type(token) is not str or not token or any(c.isspace() or not c.isprintable() for c in token):
        raise ValueError("explicit sandbox token required")
    timeout = _timeout(timeout)
    roots = files("t_tech.invest.certs").joinpath("RussianTrustedRootCA.pem").read_bytes()
    credentials = grpc.ssl_channel_credentials(root_certificates=roots)
    with grpc.secure_channel(_SANDBOX_TARGET, credentials, options=[("grpc.enable_retries", 0)]) as channel:
        yield _SandboxClient(sandbox_pb2_grpc.SandboxServiceStub(channel),
                             (("authorization", "Bearer " + token), ("x-app-name", "tinvest-devkit")),
                             timeout)
