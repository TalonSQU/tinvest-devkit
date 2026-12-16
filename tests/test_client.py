from datetime import datetime, timezone
from types import SimpleNamespace

import grpc
import pytest
from t_tech.invest.exceptions import RequestError

from tinvest_devkit.client import (
    AccountScopeError,
    OperationPaginationError,
    TInvestReadClient,
)
from tinvest_devkit.config import Settings


class FakeUsersService:
    def __init__(
        self,
        accounts=None,
        errors=None,
    ) -> None:
        self.accounts = accounts or []
        self.errors = list(errors or [])
        self.calls = 0

    def get_accounts(self):
        self.calls += 1

        if self.errors:
            raise self.errors.pop(0)

        return SimpleNamespace(
            accounts=self.accounts
        )


class FakeMarketDataService:
    def __init__(
        self,
        *,
        candles_response=None,
    ) -> None:
        self.requests = []
        self.candle_requests = []
        self.candles_response = (
            candles_response
        )

    def get_last_prices(self, **kwargs):
        self.requests.append(kwargs)

        return SimpleNamespace(
            last_prices=[]
        )

    def get_candles(self, **kwargs):
        self.candle_requests.append(kwargs)

        if self.candles_response is not None:
            return self.candles_response

        return SimpleNamespace(
            candles=[]
        )


class FakeOperationsService:
    def __init__(
        self,
        *,
        positions_response=None,
        portfolio_response=None,
    ) -> None:
        self.position_requests = []
        self.portfolio_requests = []
        self.positions_response = (
            positions_response
        )
        self.portfolio_response = (
            portfolio_response
        )

    def get_positions(self, **kwargs):
        self.position_requests.append(kwargs)

        if self.positions_response is not None:
            return self.positions_response

        return SimpleNamespace(
            account_id=kwargs["account_id"], money=[], blocked=[], securities=[],
            futures=[], options=[], limits_loading_in_progress=False,
        )

    def get_portfolio(self, **kwargs):
        self.portfolio_requests.append(kwargs)

        return self.portfolio_response


class FakeCursorOperationsService:
    def __init__(self, responses) -> None:
        self.responses = list(responses)
        self.requests = []

    def get_operations_by_cursor(self, request):
        self.requests.append(request)
        return self.responses.pop(0)


class FakeSdkClient:
    users_service = None
    market_data_service = None
    operations_service = None

    def __init__(self, token: str) -> None:
        self.token = token
        self.users = FakeSdkClient.users_service
        self.market_data = (
            FakeSdkClient.market_data_service
        )
        self.operations = (
            FakeSdkClient.operations_service
        )

    def __enter__(self):
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):
        return False


def make_settings(
    account_id: str | None = "account-1",
) -> Settings:
    return Settings(
        token="test-token",
        account_id=account_id,
    )


def unavailable_error() -> RequestError:
    return RequestError(
        grpc.StatusCode.UNAVAILABLE,
        "temporary failure",
        None,
    )


def test_get_accounts_maps_accounts() -> None:
    FakeSdkClient.users_service = FakeUsersService(
        accounts=[
            SimpleNamespace(
                id="account-1",
                name="Test",
                type=1,
                status=2,
            )
        ]
    )

    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
    )

    accounts = client.get_accounts()

    assert len(accounts) == 1
    assert accounts[0].account_id == "account-1"
    assert accounts[0].name == "Test"


def test_account_scope_binds_reads_to_selected_broker_account() -> None:
    FakeSdkClient.users_service = FakeUsersService(accounts=[
        SimpleNamespace(id="account-1", name="First", type=1, status=2),
        SimpleNamespace(id="account-2", name="Second", type=1, status=2),
    ])
    service = FakeOperationsService(positions_response=SimpleNamespace(
        account_id="account-2", money=[], blocked=[], securities=[],
        futures=[], options=[], limits_loading_in_progress=False,
    ))
    FakeSdkClient.operations_service = service
    client = TInvestReadClient(make_settings(None), client_factory=FakeSdkClient)

    second_account = client.for_account("account-2")
    result = second_account.get_positions()

    assert second_account.account_id == "account-2"
    assert result.account_id == "account-2"
    assert service.position_requests == [{"account_id": "account-2"}]


def test_account_scope_rejects_account_not_in_broker_list() -> None:
    FakeSdkClient.users_service = FakeUsersService(accounts=[
        SimpleNamespace(id="account-1", name="First", type=1, status=2),
        SimpleNamespace(id="account-2", name="Second", type=1, status=2),
    ])
    client = TInvestReadClient(make_settings(), client_factory=FakeSdkClient)

    with pytest.raises(AccountScopeError, match="not present"):
        client.for_account("unknown-account")


def test_account_scope_rejects_duplicate_broker_account_id() -> None:
    duplicate = SimpleNamespace(id="account-1", name="Duplicate", type=1, status=2)
    FakeSdkClient.users_service = FakeUsersService(accounts=[duplicate, duplicate])
    client = TInvestReadClient(make_settings(), client_factory=FakeSdkClient)

    with pytest.raises(AccountScopeError, match="not unique"):
        client.for_account("account-1")


def test_account_scope_rejects_mismatched_positions_response() -> None:
    FakeSdkClient.users_service = FakeUsersService(accounts=[
        SimpleNamespace(id="account-2", name="Second", type=1, status=2),
    ])
    FakeSdkClient.operations_service = FakeOperationsService(
        positions_response=SimpleNamespace(
            account_id="account-1", money=[], blocked=[], securities=[],
            futures=[], options=[], limits_loading_in_progress=False,
        )
    )
    client = TInvestReadClient(make_settings(None), client_factory=FakeSdkClient)
    scope = client.for_account("account-2")

    with pytest.raises(AccountScopeError, match="response account_id"):
        scope.get_positions()


def test_account_scope_rejects_mismatched_portfolio_response(monkeypatch) -> None:
    FakeSdkClient.users_service = FakeUsersService(accounts=[
        SimpleNamespace(id="account-2", name="Second", type=1, status=2),
    ])
    FakeSdkClient.operations_service = FakeOperationsService(
        portfolio_response=object(),
    )
    monkeypatch.setattr(
        "tinvest_devkit.client.map_portfolio_response",
        lambda response: SimpleNamespace(account_id="account-1"),
    )
    client = TInvestReadClient(make_settings(None), client_factory=FakeSdkClient)
    scope = client.for_account("account-2")

    with pytest.raises(AccountScopeError, match="response account_id"):
        scope.get_portfolio()


def test_operation_pagination_stops_at_configured_page_bound() -> None:
    service = FakeCursorOperationsService([
        SimpleNamespace(items=[], has_next=True, next_cursor="cursor-1"),
    ])
    FakeSdkClient.operations_service = service
    client = TInvestReadClient(make_settings(), client_factory=FakeSdkClient)

    with pytest.raises(OperationPaginationError, match="max_pages=1"):
        client.get_all_operations(max_pages=1)

    assert len(service.requests) == 1
    assert service.requests[0].account_id == "account-1"


def test_operation_pagination_rejects_repeated_cursor() -> None:
    service = FakeCursorOperationsService([
        SimpleNamespace(items=[], has_next=True, next_cursor="cursor-1"),
        SimpleNamespace(items=[], has_next=True, next_cursor="cursor-1"),
    ])
    FakeSdkClient.operations_service = service
    client = TInvestReadClient(make_settings(), client_factory=FakeSdkClient)

    with pytest.raises(OperationPaginationError, match="repeated operation cursor"):
        client.get_all_operations()

    assert [request.cursor for request in service.requests] == ["", "cursor-1"]


@pytest.mark.parametrize("max_pages", [0, -1, True, 1.5])
def test_operation_pagination_requires_positive_integer_bound(max_pages) -> None:
    client = TInvestReadClient(make_settings(), client_factory=FakeSdkClient)

    with pytest.raises(ValueError, match="max_pages must be at least 1"):
        client.get_all_operations(max_pages=max_pages)


@pytest.mark.parametrize("attempts", [
    0, -1, True, False, 1.5, 2.0, "3", None, float("inf"), float("nan"),
])
def test_retry_attempts_requires_positive_integer(attempts):
    with pytest.raises(ValueError, match="retry_attempts"):
        TInvestReadClient(make_settings(), retry_attempts=attempts)


@pytest.mark.parametrize("delay", [
    -1, True, False, float("nan"), float("inf"), -float("inf"), "0.5", None,
    pytest.param(10**400, id="overflowing-int"),
])
def test_retry_delay_requires_finite_nonnegative_number(delay):
    with pytest.raises(ValueError, match="retry_delay_seconds"):
        TInvestReadClient(make_settings(), retry_delay_seconds=delay)


@pytest.mark.parametrize("attempts,delay,expected_delays", [
    (1, 0, []),
    (3, 0.5, [0.5, 1.0]),
    (3, 0, [0, 0]),
    (2, 1, [1]),
])
def test_retry_exhaustion_preserves_final_error(monkeypatch, attempts, delay, expected_delays):
    errors = [unavailable_error() for _ in range(attempts)]
    service = FakeUsersService(errors=errors)
    monkeypatch.setattr(FakeSdkClient, "users_service", service)
    delays = []
    client = TInvestReadClient(
        make_settings(), client_factory=FakeSdkClient,
        retry_attempts=attempts, retry_delay_seconds=delay, sleep_func=delays.append,
    )
    with pytest.raises(RequestError) as caught:
        client.get_accounts()
    assert caught.value is errors[-1]
    assert service.calls == attempts
    assert delays == expected_delays


def test_unavailable_is_retried() -> None:
    service = FakeUsersService(
        errors=[
            unavailable_error(),
            unavailable_error(),
        ]
    )

    FakeSdkClient.users_service = service

    delays = []

    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
        retry_attempts=3,
        retry_delay_seconds=0.5,
        sleep_func=delays.append,
    )

    assert client.get_accounts() == []
    assert service.calls == 3
    assert delays == [0.5, 1.0]


def test_non_transient_error_is_not_retried() -> None:
    service = FakeUsersService(
        errors=[
            RequestError(
                grpc.StatusCode.UNAUTHENTICATED,
                "invalid token",
                None,
            )
        ]
    )

    FakeSdkClient.users_service = service

    delays = []

    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
        sleep_func=delays.append,
    )

    with pytest.raises(RequestError):
        client.get_accounts()

    assert service.calls == 1
    assert delays == []


def test_get_last_prices_empty_input() -> None:
    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
    )

    assert client.get_last_prices([]) == []


def test_get_last_prices_passes_ids() -> None:
    service = FakeMarketDataService()

    FakeSdkClient.market_data_service = service

    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
    )

    result = client.get_last_prices(
        [
            "instrument-1",
            "instrument-2",
        ]
    )

    assert result == []

    assert service.requests == [
        {
            "instrument_id": [
                "instrument-1",
                "instrument-2",
            ]
        }
    ]


def test_positions_use_settings_account_id() -> None:
    service = FakeOperationsService()

    FakeSdkClient.operations_service = service

    client = TInvestReadClient(
        make_settings("account-xyz"),
        client_factory=FakeSdkClient,
    )

    result = client.get_security_positions()

    assert result == []

    assert service.position_requests == [
        {
            "account_id": "account-xyz",
        }
    ]


def test_positions_require_account_id() -> None:
    client = TInvestReadClient(
        make_settings(None),
        client_factory=FakeSdkClient,
    )

    with pytest.raises(
        ValueError,
        match="account_id is required",
    ):
        client.get_security_positions()

def test_get_positions_returns_snapshot() -> None:
    service = FakeOperationsService(
        positions_response=SimpleNamespace(
            account_id="account-xyz",
            money=[],
            blocked=[],
            securities=[],
            futures=[], options=[], limits_loading_in_progress=False,
        )
    )

    FakeSdkClient.operations_service = service

    client = TInvestReadClient(
        make_settings("account-xyz"),
        client_factory=FakeSdkClient,
    )

    result = client.get_positions()

    assert result.account_id == "account-xyz"
    assert result.money == ()
    assert result.blocked_money == ()
    assert result.securities == ()

    assert service.position_requests == [
        {
            "account_id": "account-xyz",
        }
    ]


def test_get_portfolio_passes_account_id(
    monkeypatch,
) -> None:
    expected = SimpleNamespace(account_id="account-xyz")

    service = FakeOperationsService(
        portfolio_response=object()
    )

    FakeSdkClient.operations_service = service

    monkeypatch.setattr(
        "tinvest_devkit.client.map_portfolio_response",
        lambda response: expected,
    )

    client = TInvestReadClient(
        make_settings("account-xyz"),
        client_factory=FakeSdkClient,
    )

    result = client.get_portfolio()

    assert result is expected

    assert service.portfolio_requests == [
        {
            "account_id": "account-xyz",
        }
    ]


@pytest.mark.parametrize("returned_id", ["other-account", ""])
def test_direct_portfolio_rejects_mismatched_response(monkeypatch, returned_id):
    FakeSdkClient.operations_service = FakeOperationsService(portfolio_response=object())
    monkeypatch.setattr("tinvest_devkit.client.map_portfolio_response",
                        lambda response: SimpleNamespace(account_id=returned_id))
    client = TInvestReadClient(make_settings("account-1"), client_factory=FakeSdkClient)
    with pytest.raises(AccountScopeError, match="response account_id"):
        client.get_portfolio()


def test_get_portfolio_requires_account_id() -> None:
    client = TInvestReadClient(
        make_settings(None),
        client_factory=FakeSdkClient,
    )

    with pytest.raises(
        ValueError,
        match="account_id is required",
    ):
        client.get_portfolio()

def test_get_historical_candles_uses_instrument_id(
    monkeypatch,
) -> None:
    expected = object()

    service = FakeMarketDataService(
        candles_response=SimpleNamespace(
            candles=[object()]
        )
    )

    FakeSdkClient.market_data_service = service

    monkeypatch.setattr(
        "tinvest_devkit.client.map_historic_candle",
        lambda value: expected,
    )

    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
    )

    from_time = datetime(
        2026,
        8,
        1,
        tzinfo=timezone.utc,
    )

    to_time = datetime(
        2026,
        8,
        24,
        tzinfo=timezone.utc,
    )

    result = client.get_historical_candles(
        "instrument-1",
        from_=from_time,
        to=to_time,
    )

    assert result == [expected]

    request = service.candle_requests[0]

    assert request["instrument_id"] == "instrument-1"
    assert "figi" not in request
    assert request["from_"] == from_time
    assert request["to"] == to_time


def test_historical_candles_require_instrument_id() -> None:
    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
    )

    with pytest.raises(
        ValueError,
        match="instrument_id is required",
    ):
        client.get_historical_candles(
            "   ",
            from_=datetime(
                2026,
                8,
                1,
                tzinfo=timezone.utc,
            ),
            to=datetime(
                2026,
                8,
                2,
                tzinfo=timezone.utc,
            ),
        )


def test_historical_candles_validate_date_range() -> None:
    client = TInvestReadClient(
        make_settings(),
        client_factory=FakeSdkClient,
    )

    timestamp = datetime(
        2026,
        8,
        24,
        tzinfo=timezone.utc,
    )

    with pytest.raises(
        ValueError,
        match="from_ must be earlier than to",
    ):
        client.get_historical_candles(
            "instrument-1",
            from_=timestamp,
            to=timestamp,
        )
