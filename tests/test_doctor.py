import logging
from types import SimpleNamespace

import grpc
import pytest
from t_tech.invest.exceptions import RequestError

from tinvest_devkit.config import Settings
from tinvest_devkit.doctor import (
    DoctorCheck,
    DoctorReport,
    main,
    render_report,
    run_doctor,
)


class FakeDoctorClient:
    def __init__(
        self,
        *,
        accounts,
        positions=None,
        portfolio=None,
        prices=None,
        accounts_error=None,
        positions_error=None,
        portfolio_error=None,
        prices_error=None,
    ) -> None:
        self.accounts = accounts
        self.positions = (
            positions
            or SimpleNamespace(
                securities=(),
                money=(),
            )
        )
        self.portfolio = (
            portfolio
            or SimpleNamespace(
                positions=(),
            )
        )
        self.prices = prices or []

        self.accounts_error = (
            accounts_error
        )
        self.positions_error = (
            positions_error
        )
        self.portfolio_error = (
            portfolio_error
        )
        self.prices_error = (
            prices_error
        )

        self.position_requests = []
        self.portfolio_requests = []
        self.price_requests = []

    def get_accounts(self):
        if self.accounts_error:
            raise self.accounts_error

        return self.accounts

    def get_positions(
        self,
        *,
        account_id=None,
    ):
        self.position_requests.append(
            account_id
        )

        if self.positions_error:
            raise self.positions_error

        return self.positions

    def get_portfolio(
        self,
        *,
        account_id=None,
    ):
        self.portfolio_requests.append(
            account_id
        )

        if self.portfolio_error:
            raise self.portfolio_error

        return self.portfolio

    def get_last_prices(
        self,
        instrument_ids,
    ):
        self.price_requests.append(
            instrument_ids
        )

        if self.prices_error:
            raise self.prices_error

        return self.prices


def account(account_id: str):
    return SimpleNamespace(
        account_id=account_id,
    )


def test_doctor_ready_for_configured_account(
    tmp_path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "",
        encoding="utf-8",
    )

    portfolio = SimpleNamespace(
        positions=(
            SimpleNamespace(
                instrument_uid="instrument-1"
            ),
        )
    )

    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1")
        ],
        portfolio=portfolio,
    )

    report = run_doctor(
        env_file,
        settings_loader=lambda path: Settings(
            token="secret",
            account_id="account-1",
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is True
    assert report.has_warnings is False
    assert report.summary_status == "READY"

    statuses = {
        check.name: check.status
        for check in report.checks
    }

    assert statuses["Configuration"] == "OK"
    assert statuses["Broker API"] == "OK"
    assert statuses["Accounts"] == "OK"
    assert statuses["Selected account"] == "OK"
    assert statuses["Positions"] == "OK"
    assert statuses["Portfolio"] == "OK"
    assert statuses["Market data"] == "OK"

    assert fake_client.position_requests == [
        "account-1"
    ]

    assert fake_client.portfolio_requests == [
        "account-1"
    ]

    assert fake_client.price_requests == [
        ["instrument-1"]
    ]

    rendered = render_report(report)

    assert "secret" not in rendered
    assert rendered.endswith("READY")


def test_doctor_reports_configuration_failure(
    tmp_path,
) -> None:
    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: (
            (_ for _ in ()).throw(
                ValueError(
                    "TINVEST_TOKEN is required"
                )
            )
        ),
        client_builder=lambda settings: None,
    )

    assert report.ready is False
    assert report.summary_status == "NOT READY"


def test_doctor_rejects_unknown_account(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1")
        ]
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id="missing-account",
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is False

    selected = next(
        check
        for check in report.checks
        if check.name == "Selected account"
    )

    assert selected.status == "FAIL"

    assert fake_client.position_requests == []
    assert fake_client.portfolio_requests == []


def test_doctor_uses_single_account_for_probe(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1")
        ]
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id=None,
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is True
    assert report.has_warnings is True
    assert (
        report.summary_status
        == "READY WITH WARNINGS"
    )

    selected = next(
        check
        for check in report.checks
        if check.name == "Selected account"
    )

    assert selected.status == "WARN"

    assert fake_client.position_requests == [
        "account-1"
    ]

    assert fake_client.portfolio_requests == [
        "account-1"
    ]


def test_doctor_requires_selection_for_multiple_accounts(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1"),
            account("account-2"),
        ]
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id=None,
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is False
    assert report.summary_status == "NOT READY"

    selected = next(
        check
        for check in report.checks
        if check.name == "Selected account"
    )

    assert selected.status == "FAIL"

    assert fake_client.position_requests == []
    assert fake_client.portfolio_requests == []


def test_doctor_reports_broker_api_failure(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[],
        accounts_error=RuntimeError(
            "connection failed"
        ),
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id=None,
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is False

    broker_check = next(
        check
        for check in report.checks
        if check.name == "Broker API"
    )

    assert broker_check.status == "FAIL"
    assert "connection failed" in (
        broker_check.detail
    )


def test_doctor_reports_positions_failure(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1")
        ],
        positions_error=RuntimeError(
            "positions failed"
        ),
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id="account-1",
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is False

    positions = next(
        check
        for check in report.checks
        if check.name == "Positions"
    )

    assert positions.status == "FAIL"


def test_doctor_reports_portfolio_failure(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1")
        ],
        portfolio_error=RuntimeError(
            "portfolio failed"
        ),
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id="account-1",
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is False

    portfolio = next(
        check
        for check in report.checks
        if check.name == "Portfolio"
    )

    assert portfolio.status == "FAIL"


def test_doctor_reports_market_data_failure(
    tmp_path,
) -> None:
    fake_client = FakeDoctorClient(
        accounts=[
            account("account-1")
        ],
        portfolio=SimpleNamespace(
            positions=(
                SimpleNamespace(
                    instrument_uid="instrument-1"
                ),
            )
        ),
        prices_error=RuntimeError(
            "market data failed"
        ),
    )

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings(
            token="secret",
            account_id="account-1",
        ),
        client_builder=lambda settings: fake_client,
    )

    assert report.ready is False

    market_data = next(
        check
        for check in report.checks
        if check.name == "Market data"
    )

    assert market_data.status == "FAIL"


@pytest.mark.parametrize(
    ("stage", "check_name"),
    [
        ("config", "Configuration"),
        ("builder", "Broker API"),
        ("accounts_error", "Broker API"),
        ("positions_error", "Positions"),
        ("portfolio_error", "Portfolio"),
        ("prices_error", "Market data"),
    ],
)
def test_doctor_failure_does_not_render_raw_secrets(tmp_path, stage, check_name):
    token = "synthetic-token-983"
    account_id = "synthetic-account-983"
    injected = "synthetic-injected-line-983"
    raw = f"{token} {account_id}\n{injected}"
    error = RequestError(
        grpc.StatusCode.UNAUTHENTICATED, raw,
        {"authorization": token, "account_id": account_id},
    )
    settings = Settings(token=token, account_id=account_id)
    env_path = tmp_path / "synthetic-private-path-983.env"
    env_path.write_text("", encoding="utf-8")

    def loader(path):
        if stage == "config":
            raise ValueError(raw)
        return settings

    def builder(value):
        if stage == "builder":
            raise error
        errors = {stage: error} if stage.endswith("_error") else {}
        return FakeDoctorClient(
            accounts=[account(account_id)],
            portfolio=SimpleNamespace(
                positions=(SimpleNamespace(instrument_uid="instrument-1"),)
            ),
            **errors,
        )

    report = run_doctor(env_path, settings_loader=loader, client_builder=builder)
    assert not report.ready
    failed = next(check for check in report.checks if check.name == check_name)
    assert failed.status == "FAIL"
    if stage != "config":
        assert "gRPC UNAUTHENTICATED" in failed.detail
    for output in (render_report(report), repr(report)):
        for private in (token, account_id, injected, env_path.name):
            assert private not in output


def test_doctor_keeps_known_configuration_error(tmp_path):
    def missing_token(path):
        raise ValueError("TINVEST_TOKEN is required")

    report = run_doctor(tmp_path / ".env", settings_loader=missing_token)
    assert not report.ready
    assert "TINVEST_TOKEN is required" in render_report(report)


def test_cli_sanitizes_sdk_log_and_restores_filter(tmp_path, monkeypatch, caplog, capsys):
    sdk_logger = logging.getLogger("t_tech.invest.logging")
    old_filters = list(sdk_logger.filters)
    secret = "synthetic-sdk-log-secret-983"

    def fake_doctor(path):
        sdk_logger.error("raw RPC details: %s", secret)
        return DoctorReport((DoctorCheck("Broker API", "FAIL", "connection failed"),))

    monkeypatch.setattr("tinvest_devkit.doctor.run_doctor", fake_doctor)
    with caplog.at_level(logging.ERROR, logger=sdk_logger.name):
        assert main(tmp_path / ".env") == 1
    assert secret not in caplog.text
    assert "T-Invest SDK request failed" in caplog.text
    assert secret not in capsys.readouterr().out
    assert sdk_logger.filters == old_filters


def test_doctor_does_not_call_exception_str(tmp_path):
    class UnsafeError(RuntimeError):
        def __str__(self):
            raise AssertionError("exception formatting must not be used")

    report = run_doctor(
        tmp_path / ".env",
        settings_loader=lambda path: Settings("synthetic-token"),
        client_builder=lambda settings: FakeDoctorClient(
            accounts=[], accounts_error=UnsafeError()
        ),
    )
    assert not report.ready
    assert "connection failed" in render_report(report)
