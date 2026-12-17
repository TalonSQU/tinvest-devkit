"""Explicit opt-in report generation, separate from the read-only client."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

import grpc
from t_tech.invest.grpc import operations_pb2, operations_pb2_grpc, users_pb2, users_pb2_grpc

from tinvest_devkit import _transport
from tinvest_devkit._sdk_logging import safe_sdk_call
from tinvest_devkit.catalog import require_uid
from tinvest_devkit.config import Settings

MAX_REPORT_PERIOD = timedelta(days=31)


class ReportTaskNotSubmitted(RuntimeError):
    """The generation RPC was not invoked."""


class ReportTaskUncertain(RuntimeError):
    """A generation RPC was attempted; do not automatically submit again."""


@dataclass(frozen=True, repr=False)
class BrokerReportTask:
    task_id: str
    requested_account_id: str
    from_: datetime
    to: datetime


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("report dates must be timezone-aware")
    return value.astimezone(timezone.utc)


def _status(error: grpc.RpcError) -> str:
    code = error.code()
    return code.name if isinstance(code, grpc.StatusCode) else "UNKNOWN"


@safe_sdk_call
def request_broker_report(
    settings: Settings, *, account_id: str, from_: datetime, to: datetime,
    confirm: bool = False,
    rpc_timeout_seconds: float = _transport.DEFAULT_RPC_TIMEOUT_SECONDS,
) -> BrokerReportTask:
    """Submit one explicit report generation RPC after validating account identity.

    No automatic retry or polling; a lost acknowledgement is not proof of failure.
    The local 31-day bound is a conservative budget, not an upstream limit claim.
    This requests a server-side report task, not a financial or trading mutation.
    """
    if confirm is not True:
        raise ValueError("explicit confirm=True required for report generation")
    require_uid(account_id, "account_id")
    if not isinstance(settings, Settings) or not isinstance(settings.token, str) or not settings.token.strip():
        raise ValueError("valid Settings with read-only token required")
    if settings.account_id is not None and settings.account_id != account_id:
        raise ValueError("selected account differs from Settings.account_id")
    start, end = _utc(from_), _utc(to)
    if not timedelta(0) < end - start <= MAX_REPORT_PERIOD:
        raise ValueError("report period must be positive and no longer than 31 days")
    deadline = _transport._DeadlineInterceptor(rpc_timeout_seconds)
    payload = operations_pb2.GenerateBrokerReportRequest(account_id=account_id)
    getattr(payload, "from").FromDatetime(start)
    payload.to.FromDatetime(end)
    request = operations_pb2.BrokerReportRequest(generate_broker_report_request=payload)
    attempted = False
    try:
        # Exactly one application invocation of generation; no retry wrapper.
        with _transport.create_channel(options=[("grpc.enable_retries", 0)]) as channel:
            intercepted = grpc.intercept_channel(channel, deadline)
            metadata = _transport.get_metadata(settings.token)
            accounts = users_pb2_grpc.UsersServiceStub(intercepted).GetAccounts(
                users_pb2.GetAccountsRequest(), metadata=metadata)
            if sum(account.id == account_id for account in accounts.accounts) != 1:
                raise ReportTaskNotSubmitted("account identity not uniquely verified")
            rpc = operations_pb2_grpc.OperationsServiceStub(intercepted).GetBrokerReport
            attempted = True
            response = rpc(request, metadata=metadata)
            if response.WhichOneof("payload") != "generate_broker_report_response":
                raise ReportTaskUncertain("unexpected generation response; outcome unknown")
            task_id = response.generate_broker_report_response.task_id
            try:
                require_uid(task_id, "task_id")
            except ValueError:
                raise ReportTaskUncertain("missing or invalid task identity; outcome unknown") from None
            return BrokerReportTask(task_id, account_id, start, end)
    except grpc.RpcError as error:
        if attempted:
            raise ReportTaskUncertain(f"generation outcome unknown ({_status(error)})") from None
        raise ReportTaskNotSubmitted(f"account preflight failed ({_status(error)})") from None
    except (ReportTaskNotSubmitted, ReportTaskUncertain):
        raise
    except Exception:
        if attempted:
            raise ReportTaskUncertain("generation outcome unknown") from None
        raise ReportTaskNotSubmitted("report preflight failed") from None
