from datetime import datetime, timezone, timedelta

import pytest

from tinvest_devkit import report_tasks
from tinvest_devkit.config import Settings

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = START + timedelta(days=1)


@pytest.mark.parametrize("changes", [
    {"confirm": False}, {"confirm": 1}, {"account_id": ""},
    {"account_id": "wrong"}, {"from_": START.replace(tzinfo=None)},
    {"to": START}, {"to": START + timedelta(days=32)},
    {"rpc_timeout_seconds": float("inf")},
])
def test_preflight_invalid_never_connects(monkeypatch, changes):
    def forbidden(*args, **kwargs):
        pytest.fail("invalid report generation reached network")
    monkeypatch.setattr(report_tasks._transport, "create_channel", forbidden)
    values = dict(account_id="synthetic-account", from_=START, to=END, confirm=True)
    values.update(changes)
    with pytest.raises(ValueError):
        report_tasks.request_broker_report(
            Settings(token="synthetic-token", account_id="synthetic-account"), **values)


def test_generation_unavailable_never_retries(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace
    import grpc
    from t_tech.invest.grpc import users_pb2
    from tinvest_devkit.report_tasks import ReportTaskUncertain
    calls = []

    @contextmanager
    def channel(*, options):
        assert options == [("grpc.enable_retries", 0)]
        yield object()

    class SyntheticUnavailable(grpc.RpcError):
        def code(self):
            return grpc.StatusCode.UNAVAILABLE

    def fail(request, *, metadata):
        calls.append(request)
        raise SyntheticUnavailable("synthetic private detail")

    accounts = users_pb2.GetAccountsResponse()
    accounts.accounts.add(id="synthetic-account")
    monkeypatch.setattr(report_tasks._transport, "create_channel", channel)
    monkeypatch.setattr(grpc, "intercept_channel", lambda channel, deadline: channel)
    monkeypatch.setattr(report_tasks.users_pb2_grpc, "UsersServiceStub", lambda channel:
                        SimpleNamespace(GetAccounts=lambda *args, **kwargs: accounts))
    monkeypatch.setattr(report_tasks.operations_pb2_grpc, "OperationsServiceStub", lambda channel:
                        SimpleNamespace(GetBrokerReport=fail))
    with pytest.raises(ReportTaskUncertain, match="UNAVAILABLE") as error:
        report_tasks.request_broker_report(Settings(token="synthetic-token"),
            account_id="synthetic-account", from_=START, to=END, confirm=True)
    assert "private detail" not in str(error.value)
    assert len(calls) == 1
    assert calls[0].WhichOneof("payload") == "generate_broker_report_request"
