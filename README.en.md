# tinvest-devkit

[Русский — оригинал](README.md) | [English](README.en.md)

**Version 0.2.18 — development** (published release: [0.2.0](https://github.com/TalonSQU/tinvest-devkit/releases/tag/v0.2.0))

The primary goal is a reusable developer toolkit for custom applications, platforms, integrations, analytics and automation using T-Invest. A trading terminal is one consumer, not the product itself. Prefer composable modules, stable public contracts and consumer examples. Offline execution and opt-in sandbox components exist; production execution is excluded. The existing client remains strictly read-only.

The package isolates application code from official SDK structures, providing application-owned models, mapping, configuration, diagnostics and new-project scaffolding and bootstrap.

## Status and features

- Python 3.11+; t-tech-investments SDK 1.49.3 pinned: 1.55.1 upgrade BLOCKED by source/wheel TLS bundle discrepancy and Pillow SCA.
- Account discovery, money and security positions, portfolio snapshots, last prices, historical candles and executed operations.
- Portfolio: accrued coupon interest, position variation margin, average price in points, class_code and separate virtual positions; default transport distinguishes absent nested messages from explicit zero. `missing_message_fields` on the snapshot and each position lists absent wire field names; `None` means the adapter did not establish presence. Required Decimal fields retain their legacy projection for compatibility, but a missing field is not a factual zero. Virtual position dates have datetime precision (microseconds).
- Account withdrawal limits: separate money, blocked and blocked_guarantee arrays, without deriving a net available balance.
- Order book snapshots and trading status by UID: Decimal quotations, lot quantities, timestamps and order-type availability flags (not account permissions).
- Exchange snapshot view → offline preview → SQLite audit adapter: fresh read, age/gap and source checks, no order transmission.
- Durable SQLite journal of confirmed offline simulations: UUIDs, input digest, exact result, atomic replay and ID conflict detection.
- Offline share/ETF simulator: UUID intents, limit/market orders, exact prices, visible liquidity, risk limits and exact-digest confirmation; no network.
- Private single-account read-only streams: orders, stops and executions; wire presence, distinct IDs, pieces in trades and lots in orders.
- Public daily trade archives: HTTPS without a token, byte-based CSV/ZIP, UID, SHA-256, import and batch catalog.
- Local SQLite history: atomic trade/candle ZIP import, source-byte SHA-256, exact decimal/time, row multiplicity and bounded pages.
- Price/book snapshot view: current generation only, explicit age limit, distinct price sources, reject gaps/conflicts/stale data.
- Bounded price/book recovery: explicit gap, subscription generations, up to five RPCs, no hidden retries or coverage guarantee.
- Trading status stream and explicit local subscription state SUBSCRIBING/ACKNOWLEDGED/CLOSED; not trading permission or freshness.
- Anonymous trade and candle streams: filter checks, event multiplicity, distinct candle request/event enums, exact OHLC/time.
- Order book stream: explicit depth/source, filter acknowledgement, inconsistent-book rejection, exact levels and lots.
- Read-only server-side last-price stream: fixed subscription, UID acknowledgements, exact Decimal and nanos, finite deadline, no automatic recovery.
- Read-only current-day order filter: explicit one-hour window, statuses, wire presence and exact time validation; reject responses at the 100-row cap.
- Offline comparison of supplied report and operation trades by exact IDs: differences, unknown fields, duplicates and unmatched rows without financial attestation.
- Separate `report_tasks.request_broker_report` with explicit confirm=True: one generation attempt, account check, no automatic retry on unknown outcome.
- Read existing broker reports by task_id: Decimal, UTC seconds/nanos, nested field presence, page and declared row totals; no report generation.
- Read active orders, individual order state by exchange ID or request ID, and active stop orders via AccountReadScope; Decimal money and commissions. Durable order and stop observations are supported; complete broker history and live reconciliation are not established.
- Offline streaming readers for T-Invest archived trade/minute-candle CSVs and ZIPs, Decimal and exact UTC strings, local row and ZIP budgets; no network or disk extraction.
- Explicit HTTPS annual minute-candle archive download via `history_download.download_minute_archive`: ZIP/CSV/UID validation, SHA-256 and row count, temporary stream without persistent writes; no automatic redirects or retries.
- Anonymous trades in windows up to one hour, explicit source, Decimal quotations and lots; session closes for explicit UID batches with missing identities reported.
- Trading venue schedules and futures margin/tick parameters; venue and asset UID in instrument cards. Schedules do not prove current trading access.
- Offline quotation estimates for shares/ETFs, currencies, bonds and futures notional; explicit lots, currency, accrual and FX; inexact flag, no fee or collateral estimate.
- Corporate event calendars: coupons, dividends, calls, maturities and conversions; issuer reference data, not account cash flows.
- Option, structured-note and DFA cards; indicative directory and index constituents. Distinct schemas without fabricated fields.
- Specialized share, ETF and future cards: type, issuance, fund parameters, expiry and underlying position; reference trading flags.
- Specialized bond and currency cards by UID: nominal, accrued coupon, settlement currency, maturity and coupon flags; no implicit conversion.
- GetAssets catalog with 11 instrument-kind filters and BASE/ALL, instrument links; OptionsBy chains by underlying asset UID. Not a completeness or trade-access guarantee.
- Clearing certificate by asset UID: `get_clearing_certificate` retains Decimal nominal, currency, ISIN and linked instruments, checking nominal presence. Not collateral valuation or trading permission.
- Canonical instrument UID, explicit class_code for ambiguous tickers, lot, currency and minimum price increment metadata.
- Exact Decimal financial values, application-owned models and .env configuration.
- Validated account-bound read scope, bounded pagination and repeated-cursor detection.
- Bounded retry for gRPC UNAVAILABLE.
- doctor and new commands, project generation, virtual environment, dependency installation and optional Git initialization.
- Regression checks do not require a live broker; see GitHub Actions for current results.

## Safety

The public client does not place or cancel orders, create stop orders or modify accounts. Use read-only tokens. Never commit real .env files, tokens, broker exports, production databases or private financial information. See [security](docs/SECURITY.en.md).

## Requirements and installation

Python 3.11+, Git for automatic initialization and GitHub access for the pinned official SDK archive are required. SDK source: [Invest-SDK/invest-python](https://github.com/Invest-SDK/invest-python), commit 5b3bcca6 and archive SHA-256 in the manifests. This route was selected when the registry was unavailable; verify the official source before changing it.

~~~powershell
git clone https://github.com/TalonSQU/tinvest-devkit.git
cd tinvest-devkit
python -m venv .venv
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pip install --upgrade pip
& $PY -m pip install -r requirements.txt
& $PY -m pip install -r requirements-dev.txt
& $PY -m pip install -e .
& $PY -m pytest
~~~

On Linux use .venv/bin/python instead of .venv/Scripts/python.exe. Automatic project bootstrap requires the devkit source checkout, not just an installed wheel.

## CLI

~~~powershell
tinvest-devkit --help
python -m tinvest_devkit --help
tinvest-devkit new MyInvestProject
tinvest-devkit new MyInvestProject --destination "<projects-directory>"
tinvest-devkit new MyInvestProject --no-bootstrap
tinvest-devkit new MyInvestProject --no-git
~~~

By default new generates files and .venv, installs the SDK, local devkit, pytest and generated package, initializes Git and runs pytest and compileall. --no-bootstrap generates files only; --no-git skips Git initialization. Existing directories are never overwritten; real credentials are not copied. If generation fails, partial output is preserved; inspect it and choose a new target or move it manually before retrying. Names start with an ASCII letter and end with a letter or digit; normalized names must not be Python keywords, standard-library names, reserved Windows device names or devkit/SDK/pytest names. Bootstrap installs test dependencies from requirements-dev.txt.

Starter structure: docs/ARCHITECTURE.md and docs/ARCHITECTURE.en.md, src/myinvestproject/{__init__.py,main.py}, tests/{__init__.py,test_smoke.py}, .env.example, .gitattributes, .gitignore, pyproject.toml, pytest.ini, README.md and README.en.md. Russian documentation is primary. The starter application discovers accounts; the smoke test checks imports.

## Configuration and diagnostics

Create local .env from .env.example:

~~~text
TINVEST_TOKEN=
TINVEST_ACCOUNT_ID=
~~~

A token is required; account ID is optional for account discovery. Account-specific requests require an explicit ID or configured settings. Environment variables take precedence over file values.

~~~powershell
tinvest-devkit doctor
tinvest-devkit doctor --env "<project-directory>/.env"
~~~

Doctor checks Python, SDK, configuration file, broker connectivity, accounts, selected account, positions, portfolio and market data. READY and READY WITH WARNINGS exit 0; NOT READY exits 1. If only one account is available, diagnostics may use it with a warning; multiple accounts require explicit selection. Doctor excludes raw exceptions from its report, retaining the stage and known gRPC status. The CLI sanitizes records from the known SDK logger during diagnostics. Still sanitize output before sharing; other application logs and SDK telemetry require separate verification.

## Python examples

~~~python
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import load_settings

client = TInvestReadClient(load_settings())
for account in client.get_accounts():
    print(account.account_id, account.name, account.status)
~~~

Explicitly choose a validated broker ID:

~~~python
scope = client.for_account("your-account-id")
positions = scope.get_positions()
portfolio = scope.get_portfolio()
operations = scope.get_all_operations(max_pages=100)
for operation in operations:
    print(operation.timestamp, operation.operation_type, operation.description)
for position in positions.securities:
    print(position.ticker, position.balance, position.instrument_uid)
for position in portfolio.positions:
    print(position.ticker, position.quantity, position.current_price)
~~~

Account scope requires exactly one ID match in the account list and validates IDs echoed by position and portfolio snapshots. It is not a substitute for token authorization. Direct get_positions, get_portfolio, get_security_positions and get_all_operations methods also accept account_id.

Executed operation history is complete within the configured page bound or raises OperationPaginationError. A repeated cursor or missing next_cursor when has_next=True is an error. Commissions and trades are included when returned by the broker.

~~~python
instrument = client.get_instrument("instrument-uid")
instrument = client.resolve_instrument("SBER", class_code="TQBR")
prices = client.get_last_prices(["instrument-uid-1", "instrument-uid-2"])
for price in prices:
    print(price.instrument_uid, price.price, price.timestamp)
~~~

Ticker resolution never picks an arbitrary first match. FindInstrument returns short records; after selecting a single UID, the client requests the full GetInstrumentBy card on the same channel. Specify class_code when multiple UIDs match: error candidates contain InstrumentCandidate without currency or price increment, and no detail RPCs are issued. UID, ticker and class are checked before returning the full Instrument. Use instrument_id instead of deprecated FIGI in market requests.

~~~python
from datetime import datetime, timezone

candles = client.get_historical_candles(
    "instrument-uid",
    from_=datetime(2026, 8, 1, tzinfo=timezone.utc),
    to=datetime(2026, 8, 24, tzinfo=timezone.utc),
)
~~~

## Precision, models and retries

money_value_to_decimal and quotation_to_decimal in tinvest_devkit.mapper convert units/nano into Decimal without intermediate float. Models: Account, Trade, Operation, LastPrice, Instrument, SecurityPosition, MoneyPosition, PositionsSnapshot, PortfolioPosition, PortfolioSnapshot and HistoricCandle. Position snapshots include money, blocked money, securities and loading-state metadata. Portfolio snapshots retain broker data rather than calculating application P&L.

Three attempts by default for UNAVAILABLE with 0.5 and 1.0-second delays. retry_attempts must be an integer of at least 1 and retry_delay_seconds a finite nonnegative number; booleans are rejected. The default transport uses four SDK request-object adapters, without Client/error-hub initialization or order services, and sets a 10-second deadline per unary RPC and does not retry DEADLINE_EXCEEDED. rpc_timeout_seconds configures this deadline; custom client_factory callers own transport and deadline policy. This is not an overall pagination deadline. Authentication, rate-limit and other unconfirmed transient failures are not retried automatically.

~~~python
client = TInvestReadClient(load_settings(), retry_attempts=5, retry_delay_seconds=1.0, rpc_timeout_seconds=15.0)
~~~

## Architecture and testing

T-Invest API → official SDK → client.py → mapper.py / models.py → application. Strategies, accounting, P&L, tax rules, storage, bots and interfaces belong to consuming projects.

The ordinary suite uses fake SDK services, temporary directories and fake command runners. Live connectivity is checked separately through doctor; bootstrap changes require an independent temporary project. SDK 1.49.3 emits warnings about deprecated FIGI fields in request structures; this does not establish a devkit defect. Do not suppress warnings before diagnosis.

## Documentation

- [Contents](docs/INDEX.en.md)
- [Architecture](docs/ARCHITECTURE.en.md), [development](docs/DEVELOPMENT.en.md), [troubleshooting](docs/TROUBLESHOOTING.en.md), [security](docs/SECURITY.en.md).
- [Engineering decisions](docs/ENGINEERING_DECISIONS.en.md), [API contract snapshot](docs/TINVEST_API_BASELINE.en.md), [Rust practices](docs/RUST_ENGINEERING_GUIDE.en.md).
- [Changelog](CHANGELOG.en.md), [0.2.0 release evidence](docs/RELEASE_0_2_0.en.md), [historical 0.1.1 report](docs/RELEASE_0_1_1.en.md), [daily report](docs/DAILY_REPORT_2026-12-14.en.md), [roadmap](docs/ROADMAP.en.md).

Source is in src/tinvest_devkit, examples in examples, tests in tests. Licensed under [Apache-2.0](LICENSE). This independent tool is not an official T-Bank product and does not provide investment advice.

## Managed read session

For sequential requests, explicitly reuse the transport:

~~~python
with client.session() as session:
    scope = session.for_account("your-account-id")
    positions = scope.get_positions()
    portfolio = scope.get_portfolio()
~~~

The session is valid only inside the block and its creating thread. After exit, RPCs via session and any AccountReadScope created in it are rejected; the parent client remains usable. Nesting and token changes are rejected; standard per-RPC deadline and bounded retry policy remain. Ordinary methods outside a session still open a separate channel. Sessions do not cache responses, create atomic snapshots or override broker limits. Custom client_factory callers own transport and resource cleanup.
