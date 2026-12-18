# Architecture

[Русский — оригинал](ARCHITECTURE.md) | [English](ARCHITECTURE.en.md)

The primary goal is a reusable developer toolkit for custom applications, platforms, integrations, analytics and automation using T-Invest. A trading terminal is one consumer, not the product itself. Prefer composable modules, stable public contracts and consumer examples. Offline execution and opt-in sandbox components exist; production execution is excluded.

## Purpose and boundaries

tinvest-devkit is an integration layer between a Python application and the official T-Invest SDK. It isolates application code from SDK structures, providing immutable application-owned models, mapping, configuration, diagnostics and project creation. Strategies, accounting, taxation, P&L, application-specific persistence, bots and interfaces belong to consuming applications. The devkit provides dedicated reusable SQLite evidence and history stores; consumers own retention and lifecycle.

~~~text
Application → TInvestReadClient → t-tech-investments SDK → T-Invest API
T-Invest API → SDK response → mapper.py → models.py → Application
~~~

## Modules

| Module | Responsibility |
|---|---|
| config.py | Read .env, TINVEST_TOKEN and optional TINVEST_ACCOUNT_ID, validate Settings; no network access. Environment variables take precedence. |
| models.py | Frozen application-owned dataclasses: Account, Trade, Operation, LastPrice, Instrument, SecurityPosition, MoneyPosition, PositionsSnapshot, PortfolioPosition, PortfolioSnapshot, HistoricCandle. |
| mapper.py | Map SDK responses to models: Quotation, MoneyValue, operations, prices, instruments, positions, portfolio and candles; no accounting policy. |
| client.py | Read accounts, operations, market data, positions and portfolio; ID resolution, pagination and bounded retry. |
| _transport.py | SDK TLS channel and read-only generated unary-service adapters; per-RPC deadline, no SDK error-hub initialization. |
| doctor.py | Environment and broker API readiness checks. |
| scaffold.py | Deterministic file generation without network or installation. |
| bootstrap.py | Plan and execute project setup commands sequentially. |
| __main__.py | Thin CLI orchestration of doctor and new. |

## Financial precision

~~~text
units + nano / 1_000_000_000 → Decimal
~~~

Never use float as an intermediate monetary type. Models belong to the devkit, not the SDK; applications should not depend on raw responses.

## Read-only client and accounts

The facade intentionally excludes placement or cancellation of regular and stop orders, and account modification. This is a persistent architectural boundary. Any future execution layer must be separate, with its own safety model.

TInvestReadClient.for_account reads GetAccounts, requires exactly one ID match and returns AccountReadScope without an override ID argument. Position and portfolio snapshots must echo the chosen ID. The account is not cached or persisted. The scope aids routing, not token authorization.

## Instruments and market data

GetInstrumentBy uses UID and checks the response identity. Ticker discovery filters exact case-insensitive matches; multiple UIDs require class_code, conflicting metadata for one UID is an error. Lot, currency and minimum price increment are metadata, not trading decisions. FindInstrument returns InstrumentShort without currency or tick size: one-pass UID selection, then GetInstrumentBy on the same channel with UID/ticker/class verification only for a unique match; ambiguity yields InstrumentCandidate records without detail RPCs. LastPrice and HistoricCandle requests use instrument_id instead of deprecated FIGI; timestamps, volume and candle completeness are preserved.

## Retries and operations

Only UNAVAILABLE is retried automatically: three attempts by default with 0.5/1.0-second delays. UNAUTHENTICATED, rate limits and other failures are not retried without a separate policy. Default transport sets rpc_timeout_seconds=10.0 per unary RPC (not per whole method or pagination), disables internal gRPC retries, and does not retry DEADLINE_EXCEEDED. Custom client_factory callers own deadline policy. TLS and metadata are reused from the pinned SDK. Adapters construct request objects, retain the previous custom client_factory call contract and do not instantiate stream services. Order/stop-order SDK services are instantiated on demand for reads only; mutations are not exposed.

GetOperationsByCursor reads executed operations until has_next=false. Default max_pages=100, limit=1000. A repeated or missing next cursor while has_next, or exceeding the bound, raises OperationPaginationError. Partial lists must not masquerade as complete history.

## Positions and portfolio

get_positions returns PositionsSnapshot: account ID, money, blocked money, securities and loading-state metadata. get_security_positions is a convenience list of securities only. get_portfolio returns an application-owned snapshot with broker aggregates and positions; it does not calculate tax, FIFO or user-specific returns.

## Diagnostics

Doctor checks Python, SDK, .env, configuration, connectivity, accounts, selected account, positions, portfolio and market data. Any FAIL yields NOT READY (1); WARN without FAIL yields READY WITH WARNINGS (0); neither yields READY (0). An only available account may be used for diagnostics with a warning; multiple accounts require explicit selection. Failures are localized to their layer, not hidden behind success.

## Project generation

Scaffold creates .env.example, .gitignore, .gitattributes, pyproject.toml, pytest.ini, README and architecture documentation in Russian and English, src package, starter main and tests. It refuses to overwrite an existing directory and never creates a real .env, copies credentials, installs packages or calls the broker.

Bootstrap requires the devkit source checkout and generated project. BootstrapCommand records a sequential runner plan: venv → upgrade pip → SDK dependencies → local editable devkit → requirements-dev.txt → editable generated project → optional git init and git branch -M main → pip check → pytest → compileall. The absolute devkit path is used only during bootstrap, not stored in generated source. Fake runners test the plan without execution. CLI new performs both stages by default; --no-bootstrap generates files only, --no-git skips Git.

## Acceptance and failure boundaries

Unit tests use fake SDK/services, fake runners, tmp_path and monkeypatch without tokens, real accounts, external network or environment installation. Transport tests use local loopback gRPC. Verify doctor with an authorized real read-only token and bootstrap in a temporary project separately; remove only confirmed temporary projects afterward.

Failure boundaries: missing token — config/doctor; invalid account — client/doctor; incompatible SDK representation — mapper; existing directory — scaffold; pip/Git/venv failure — bootstrap.

## Security and maintenance

Production access is read-only; never generate or copy secrets; exclude real .env from Git. Sanitize tokens, account IDs and private data before sharing logs. .gitattributes uses LF for Python/Markdown/configuration, CRLF for PowerShell/CMD/BAT and binary for images/databases.

Future work: read-only API coverage, stable models, SDK compatibility, deterministic tests, reliable bootstrap, diagnostics and documentation. Do not introduce UI or application-specific accounting without a separate goal.

[Contents](INDEX.en.md) | [Security](SECURITY.en.md) | [Development](DEVELOPMENT.en.md)

## Managed session

TInvestReadClient.session() is an explicit context for sequential read-only RPCs. The parent opens one transport via its client_factory, and the child borrows it while retaining retry/deadline and Settings. The borrowing factory checks active state, token, thread and absence of reentrant calls; it is invalidated before the original context closes. AccountReadScope obtained in a session cannot perform RPCs after exit. No global pool, shared state across sessions, response cache or atomicity promise. Ordinary parent methods retain a channel per call. Custom factory cleanup and transport policy depend on its implementation. This is not a sandbox against deliberate Python attribute mutation or a multithreaded API.

## Terminal foundation

The [platform plan](TERMINAL_PLATFORM.en.md) expands the goal without changing the read-only boundary. `get_order_book(uid, depth=20)` and `get_trading_status(uid)` reuse unary deadline/retry/session and validate the response UID. Depth 1..50 is a local defensive bound, not a promise of broker support for every value. Book quantities are lots; prices are raw Decimal quotations, not universal cash values. Timestamps and values are retained as decoded by the SDK; absent timestamp/price cannot reliably be distinguished from SDK defaults, and freshness or trading permission is not inferred. Separate offline and opt-in sandbox execution components exist; production execution is excluded.

`catalog.py` contains application-owned immutable catalog and option models. `get_asset_catalog(scope=CatalogScope.BASE, kind=None)` returns assets, nested instruments and links, preserving identities and original types; duplicate identities within one collection or missing required UIDs fail. Links outside the response and instruments in different asset groups are retained. `get_option_chain(asset_uid, expected_position_uid=None)` uses OptionsBy instead of deprecated Options and retains lot, tick, strike/currency, expiry, option terms and trade flags. Asset and position UIDs are not interchangeable. Flags and decoded values do not prove trading permission, freshness or completeness.

`market_history.py`: immutable TradeTape and ClosePriceBatch. UTC window up to one hour, explicit source, identity and bounds checks; anonymous event multiplicity retained. Empty close-price batch never calls RPC; missing identities separate. See [platform plan](TERMINAL_PLATFORM.en.md).

`history_csv.py` is an independent offline streaming text archive parser without network or writes. Validates schema, UID, line/row budgets; preserves UTC strings and Decimal. Consumer owns safe download, atomic storage and rollback after a late validation failure. See [platform plan](TERMINAL_PLATFORM.en.md).

`instrument_reference.py` provides immutable venue schedules and futures parameters; SDK epoch timestamps in calendar are mapped to unknown (None), margin response does not attest requested UID. See [platform plan](TERMINAL_PLATFORM.en.md).

### Monetary precision

MoneyValue and Quotation are converted from integer `units * 1_000_000_000 + nano` to Decimal at up to nine fractional places without context-dependent Decimal arithmetic. The caller's context is not modified. Subsequent consumer computations have their own rounding rules.

For the supported consumer entry points and current execution/storage boundaries, see [Consumer API](CONSUMER_API.en.md).
