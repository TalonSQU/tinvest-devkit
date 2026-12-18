"""Explicit sandbox-only unary adapter. No production endpoint or automatic retries."""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
from importlib.resources import files
import math

import grpc
from t_tech.invest.grpc import common_pb2, orders_pb2, sandbox_pb2_grpc

from .offline_execution import Kind, NANO, OrderIntent, Side, TimeInForce, _account, _nanos, _uuid
from .order_reads import OrderIdKind
from .sandbox_command_journal import CommandKind, CommandState, SandboxCommand
from .sandbox_observation import OrderStatus, SandboxObservation, reconcile_order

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
