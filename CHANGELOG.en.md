# Changelog

[Русский — оригинал](CHANGELOG.md) | [English](CHANGELOG.en.md)

All notable changes to this project are documented in this file.

## 0.2.19 — development

- Bounded point-in-time replay with explicit availability.

## 0.2.18 — development

- Preserve partial scaffold output on failure and refuse file collisions.

## 0.2.17 — development

- Exclude local database files and SQLite sidecars from Git and source distributions.

## 0.2.16 — development

- Reconcile historical roadmap candidates with verified main workflow evidence.

## 0.2.15 — development

- Check current version metadata across bilingual documentation in regression tests.

## 0.2.14 — development

- Align README and roadmap with accepted bootstrap and release evidence.

## 0.2.13 — development

- Protect existing Git repositories and virtual environments during bootstrap.

## 0.2.12 — development

- Reject file/directory conflicts in distributions.

## 0.2.11 — development

- Preserve native configuration key case semantics.

## 0.2.10 — development

- Align security documentation with current sandbox and egress boundaries.

## 0.2.9 — development

- Align architecture documentation with implemented components.

## 0.2.8 — development

- Validate bootstrap source identity and installed dependencies.

## 0.2.7 — development

- Reject ambiguous distribution paths and special wheel members.

## 0.2.6 — development

- Clarified batch reconciliation status semantics without changing behavior.

## 0.2.5 — development

- Explicit local bootstrap source and preflight before scaffolding.

## 0.2.4 — development

- Isolate settings loading from process environment mutation.

## 0.2.3 — development

- Rebuild and smoke sdist wheel; reject ambiguous cross-platform archive paths.

## 0.2.2 — development

- Check documentation version and consumer import parity.

## 0.2.1 — development

- Reconcile release documentation with published tag and CI evidence.

## 0.2.0 — released 2026-12-18

Reusable developer toolkit: read-only API, instrument catalog, market history and streams, durable account observations, offline cash simulation, explicit sandbox adapter, scaffolding and consumer import contract. SDK remains pinned to 1.49.3 (source commit `5b3bcca6af9d3a4e0bc347261ee6f6493acfe814`); #76 remains blocked. No production execution, live acceptance or completeness guarantee.

## 0.1.99 — candidate

- Document consumer imports and smoke installed wheel.

## 0.1.98 — candidate

- Refresh roadmap and 0.2.0 acceptance criteria.

## 0.1.97 — candidate

- Opt-in stop price and creation-time comparison.

## 0.1.96 — candidate

- Validate indexed REST observation metadata.

## 0.1.95 — candidate

- Durable REST stop observations.

## 0.1.94 — candidate

- Typed REST order observation reads.

## 0.1.93 — candidate

- Typed private journal reads after restart.

## 0.1.92 — candidate

- Batch correlation of private events and REST observations by exact account-scoped IDs.

## 0.1.91 — candidate

- Unknown enums and unconfirmed price presence no longer establish equality during reconciliation.

## 0.1.90 — candidate

- Compare private trade events with REST fills using explicit cash lot size and currency.

## 0.1.89 — candidate

- Compare stop stream child order types with the corresponding REST enum, preserving unknown values.

## 0.1.88 — candidate

- Handle broker-internal or reassigned stream order IDs conservatively during REST comparison.

## 0.1.87 — candidate

- Compare private order and stop stream observations against explicit REST snapshots without asserting gap completeness.

## 0.1.86 — candidate

- Add a dedicated private stream journal with explicit session gaps and bounded storage.

## 0.1.85 — candidate

- Add a dedicated SQLite store for explicitly supplied order observations with identity checks and bounded pagination.

## 0.1.84 — candidate

- Inspect uncertain ordinary sandbox commands through read-only order-state requests without journal mutation.

## 0.1.83 — candidate

- Assess observed effects of uncertain sandbox order commands without automatic retries or journal changes.

## 0.1.82 — candidate

- Add basic sandbox stop submit/cancel, bounded historical queries and journal protection. Mock-tested only.

## 0.1.81 — candidate

- Add an explicitly enabled fixed-endpoint sandbox adapter with one-time journal claims and conservative uncertain outcomes. Mock-tested only.

## 0.1.80 — candidate

- Add a durable local sandbox command claim journal with explicit uncertain and terminal outcomes. No broker transport.

## 0.1.79 — candidate

- Add a deterministic offline terminal consumer example with explicit local journal confirmation and replay.

## 0.1.78 — candidate

- Pure validation of normalized sandbox order observations, including fill progression and terminal consistency. No transport or broker calls.

## 0.1.77 — candidate

- Offline snapshot adapter checks reported limit-order price bounds at capture; missing bounds are not invented. Digest v1 and journal schema remain unchanged.

## 0.1.76 — candidate

- Observed EXCHANGE book to offline preview adapter: new read, age/gap/source/scope, exact time and end-to-end SQLite audit; existing v1 digest unchanged.

## 0.1.75 — candidate

- Explicit local SQLite audit journal for confirmed offline simulations: transactional UUID/digest replay, exact canonical result, separate SHA, conflicts rejected, catalog; no raw account inputs.

## 0.1.74 — candidate

- Pure offline cash share/ETF: immutable intent, separate UUIDs, limit/market orders, integer nanos, visible liquidity, per-order risk, exact confirmation and bounded audit without network.

## 0.1.73 — candidate

- Read-only OrderStateStream/TradesStream: one explicit account, checked ack/account_id, orders/stops and executions in pieces, exact prices/nanos and presence. No mutations, implicit retries or coverage guarantee.

## 0.1.72 — candidate

- Public daily trade history: strict CSV/ZIP download without token/retries, UID/hash, atomic raw-byte import; SQLite batch catalog with keyset pagination.

## 0.1.71 — candidate

- Local SQLite candle/trade archive store: one transaction per validated archive, exact SHA-256, retain all rows, identical-file idempotency and bounded pages.

## 0.1.70 — candidate

- Price/book snapshot view: current generations, age by market and monotonic time, separate sources, gap/conflict/closure invalidation. Not proof of completeness or trading suitability.

## 0.1.69 — candidate

- Opt-in price/book recovery: gap before new subscription, generations, bounded attempts/backoff, no retry of protocol/permission errors. Not historical gap filling.

## 0.1.68 — candidate

- Info trading status stream with exact timestamps and available market flags; local subscription state for all five market streams, no freshness or trading permission inference.

## 0.1.67 — candidate

- Trade and candle streams on the shared bounded pull/TLS path. Explicit sources and intervals, acknowledgement/OHLC checks, nanos, no dedup or false finality.

## 0.1.66 — candidate

- Order book MarketDataServerSideStream: depth, source, UID, is_consistent, levels and price/limit presence checks; shared bounded pull and TLS path.

## 0.1.65 — candidate

- MarketDataServerSideStream: fixed last-price subscriptions, acknowledgement validation, ping, exact prices/time, bounded pull, cancellation and explicit interruption; TLS controls. No automatic recovery.

## 0.1.64 — candidate

- GetOrders advanced_filters: read-only one-hour window, explicit statuses, timestamp/status validation, 100-row cap and wire presence for filtered orders/fills. Not deep history.

## 0.1.63 — candidate

- Offline comparison of observed report/operation trade fields by exact IDs, preserving every index, explicit differences, unknown fields and ambiguity. Not accounting reconciliation or coverage attestation.

## 0.1.62 — candidate

- Separate explicit broker report generation: account and date checks, one invocation without retries, unknown acknowledgement distinct from no submission. Read-only client unchanged.

## 0.1.61 — candidate

- Read existing GetBrokerReport tasks (read oneof), wire presence, all 27 fields, Decimal, exact UTC seconds/nanos and bounded checked pagination. No generation or ledger reconciliation.

## 0.1.60 — candidate

- Explicit GetHistory for annual minute candles: verified HTTPS with fixed origin, HTTP/ZIP/CSV budgets, SHA-256, temporary file and full consumption before return; synthetic TLS. No automatic retries, trade download or coverage guarantee.

- Build reproducibility: mandatory third Linux replica, retaining all-wheel equality and at least two matching environments per OS (main 0.1.59 run 49991882885).

## 0.1.59 — candidate

- `history_zip.py`: bounded streaming local ZIP readers reusing existing CSV parsers; central directory, member type/name, size/row budget, CRC and UTF-8 checks. No network, disk writes or new dependencies.

## 0.1.58 — candidate

- GetPortfolio preserves nested-message presence through pinned protobuf. Missing additional fields return None, explicit virtual expiry epoch is retained; `missing_message_fields` identifies missing fields without changing required Decimal projections. Datetime precision is microseconds; legacy factories cannot establish presence.

## 0.1.57 — candidate

- GetAssetBy: clearing certificate by asset UID, type and oneof validation, exact nominal with wire-presence validation through the pinned protobuf stub; existing read-only transport, deadlines and retries.

## 0.1.56 — candidate

- Additional GetPortfolio fields from the pinned SDK, separate virtual positions and account_id validation for direct calls as well. No trading operations or derived aggregate margin.

## 0.1.55 — candidate

- Bounded public SDK registry sweep: baseline 1.49.3, all four known newer releases and additional discovered stable universal wheels. RECORD and DER fingerprints without installation, separate unavailable index, version not listed in the observed index, and rejected evidence statuses. Integrity rejection exits 1; transport blocks remain diagnostic.

## 0.1.54 — candidate

- GetWithdrawLimits: separate money, blocked and collateral arrays by currency; requested account context, not verified echoed identity. No derived available balance.

## 0.1.53 — candidate

- Added static SDK 1.51.0 candidate audit: exact Git tree/blob, SHA-256, RECORD, source/wheel content and dependency contracts. Isolated diagnostic workflow; production pin unchanged.

## 0.1.52 — candidate

- Exact MoneyValue/Quotation conversion through integer units and nano, independently of the caller's Decimal precision, exponent limits and traps. Boundary-value and sign regressions.

## 0.1.51 — candidate

- GetPositions retains separate futures/option balances, security position UID and exchange block flag. Shared read path validates returned account_id; legacy get_security_positions projects the snapshot.

## 0.1.50 — candidate

- Added OptionBy, StructuredNoteBy, DfaBy/Dfas and Indicatives. Retain structured-note terms, DFA parameters and index weights; do not fabricate fields absent from pin.

## 0.1.49 — candidate

- Added ShareBy, EtfBy and FutureBy, extended shared reference flags across five classes. Futures underlying position UID does not substitute for asset UID; commissions and collateral are reference parameters.

## 0.1.48 — candidate

- Added GetBondCoupons, GetDividends and GetBondEvents with explicit UTC window, separate event dates/currencies and validation of available identities and event type. Reference events are not account cash movements.

## 0.1.47 — candidate

- Added offline quotation estimates for shares/ETFs, currencies, bonds and futures notional. Exact rational intermediates, explicit FX/accrual, deterministic Decimal estimate with Inexact flag; no broker or fees.

## 0.1.46 — candidate

- Added BondBy/CurrencyBy and immutable specialized cards. Nominal, accrued coupon and settlement currency remain separate; no valuation or implicit FX.

## 0.1.45 — candidate

- Preserve requested GetOrderState price kind; GetOrders leaves request context unknown. Retire the separate problem log per owner decision; history remains in Git.

## 0.1.44 — candidate

- Added TradingSchedules and GetFuturesMargin, venue and asset UID on instrument cards; unknown calendar times are not presented as 1970. SDK pin unchanged.

## 0.1.43 — candidate

- Added bounded streaming offline CSV readers for documented historical trades and minute candles. Exact Decimal/UTC strings, UID, schema and budget validation; no download or extraction.

## 0.1.42 — candidate

- Added GetLastTrades and GetClosePrices: UTC windows up to one hour, trade source, preserve identical anonymous events, bounded close-price batches with explicit missing identities. SDK pin unchanged.

## 0.1.41 — candidate

- Read-only account audit: active orders, individual order state and active stops via AccountReadScope. Separate exchange/request/stop IDs; lots, fills, commissions and trailing data retained. SDK pin unchanged; no mutations.

## 0.1.40 — candidate

- Added asset catalog and option chains: 11 instrument-kind filters, distinct asset/instrument/position UIDs, links, strikes, expiry and availability flags. Reject duplicate/empty identities; SDK pin unchanged.

## 0.1.39 — candidate

- Started custom terminal foundation: read-only order book and trading status by UID, response validation and synthetic integration tests. Separate execution layer planned, not implemented. SDK pin unchanged.

## 0.1.38 — candidate

- CI target installation, bootstrap smoke and wheel/sdist checks use temporary tracked source copies. CI forbids build/dist at checkout root; temporary sources and distributions are removed after checks. SDK pin unchanged.

## 0.1.37 — candidate

- Added a read-only root check after checkout, installation, tests and build; unknown entries are detected without automatic deletion. Started a cumulative development problem log. SDK pin unchanged.

## 0.1.36 — candidate

- Added synthetic TLS RPC benchmarking with default and local subchannel pools, TLS verification and channel closure checks. Handshakes are not measured. SDK pin unchanged.
- Build reproducibility uses a third Windows replica, retaining a same-environment pair and requiring wheel equality across all three; addresses repeated runner-image rollout blockage.

## 0.1.35 — candidate

- Added a separate Windows WFP IPv6 control: loopback, Winsock code and event 5157; network unreachability is not evidence of firewall denial. Firewall rules and SDK pin unchanged.

## 0.1.34 — candidate

- Included TLS scenarios in independent Linux/Windows egress audits; separated temporary certificate preparation from the observed Python process and added fail-closed test execution evidence. SDK pin unchanged.

## 0.1.33 — candidate

- Added pinned SDK TLS integration tests: temporary trusted CA, untrusted CA, wrong IP SAN, and offline verification of default trust-bundle forwarding. Production transport and SDK pin unchanged.

## 0.1.32 — candidate

- Added bounded RPC resource-endurance benchmark with private memory and open process resources, positive controls and separate processes. SDK pin unchanged; absence of leaks is not established.

## 0.1.31 — candidate

- Added a separate OSV check of public source commit SHAs with a positive control; no findings leaves coverage PARTIAL. SDK pin unchanged.

## 0.1.30 — candidate

- Extended wheel reproducibility CI to two separate runner environments per OS, strict builder-report comparison and pinned report-transfer actions. SDK pin unchanged.

## 0.1.29 — candidate

- Added a separate read-only RPC RSS/working-set benchmark: a fresh process per mode, positive control and channel lifecycle checks. SDK pin unchanged; this measurement does not establish absence of leaks.

## 0.1.28 — candidate

- Added early validation of retry count and delay; regression tests for retry exhaustion and preservation of the final error. SDK pin unchanged.

## 0.1.27 — candidate

- Added independent read-session benchmark and owner-run remote branch hygiene with bundle recovery and atomic deletion. SDK pin unchanged; actual cleanup requires owner apply.

## 0.1.26 — candidate

- Unified hash-locked CI/Stack target setup in fresh venvs; verified wheelhouse, inventory and pip check. Ordinary bootstrap and WFP remain separate.

## 0.1.25 — candidate

- Pinned verified build-tool wheelhouse for Stack/WFP with negative and positive PEP517 controls. SDK pin unchanged.

## 0.1.24 — candidate

- Added reproducible Poetry-core 1.9.0/2.1.0 optional dependency experiment on a synthetic fixture without SDK. Mechanism reproduced on Windows/Linux; provenance and SDK upgrade remain BLOCKED.

## 0.1.23 — candidate

- Added bounded static comparison of legacy Poetry and wheel dependency contracts: Python markers, extras, normalized specifiers, SHA-256 and rejection of unsupported forms. SDK 1.55.1 remains BLOCKED.

## 0.1.22 — candidate

- Hash-pinned the entire SCA scanner toolchain for eight CI targets; external OSV control before installation and exact inventory. SDK pin unchanged; SDK/devkit SCA remains PARTIAL.

## 0.1.21 — candidate

- Added automated synthetic SDK transport observation through Windows Filtering Platform on a disposable GitHub runner, with controls and bounded event classification. SDK pin unchanged; owner's Windows/live acceptance separate.

## 0.1.20 — candidate

- Added bounded SDK source/wheel comparison without installation; independent Windows acceptance recorded TLS/version divergence and Pillow SCA. Working SDK remains 1.49.3; plan #35 not accepted.

## 0.1.19 — candidate

- Added bounded static SDK wheel verification using pinned SHA-256 and RECORD without import/installation, negative tests and independent 1.55.1 wheel evidence. Compatibility and provenance remain open; SDK pin unchanged.

## 0.1.18 — candidate

- Dedicated CI builder with pinned pip, setuptools and poetry-core hashes. Repeat devkit and current SDK wheel builds from clean copies with fixed SOURCE_DATE_EPOCH and SHA-256 comparison on Windows/Linux Python 3.11. Stack and normal installation unchanged.

## 0.1.17 — candidate

- Added explicit `--windows-native` registry diagnostic: system curl/Schannel, no TLS bypass, redirects or external fallback; bounded size and time, existing hash/METADATA verification. System certificates and SDK pin unchanged.

## 0.1.16 — candidate

- Eight CI wheel locks derived from verified main 0.1.15, mandatory pre-install SHA-256 checking via pip --require-hashes, separate SDK source archive with existing digest. Build tooling still version-pinned only; local wheel and SCA scanner outside hash lock.

## 0.1.15 — candidate

- Pinned CI runtime/test and PEP 517 build dependencies in separate constraints. Added strict installed inventory verification and selected wheel/SDK source SHA-256 ledger from pip --report; not an independently approved hash lock. Public library metadata and bootstrap remain unconstrained by CI pins.

## 0.1.14 — candidate

- Expanded Stack to eight environments: Windows/Linux × Python 3.11–3.14. Regression on 3.12–3.14, SCA in all eight environments, and SHA-256 of canonical installed name/version inventory; required 3.11 CI unchanged. Inventory is not a lockfile or distribution digest.

## 0.1.13 — candidate

- Scoped filtering of default unary SDK records hides raw details/tracking ID before handlers; unrelated logger calls, levels and handlers unchanged. Real RPC and overlapping thread tests.
- Registry diagnostics distinguish DNS, TLS, timeout and connection errors without echoing raw text.

## 0.1.12 — candidate

- Added a diagnostic official SDK wheel probe without installation: registry URL and SHA-256, byte and METADATA verification, rejection of redirects outside the project. Registry unavailability is recorded separately; SDK pin unchanged.

## 0.1.11 — candidate

- Added explicit read-only session `with client.session() as session`: one transport for sequential requests, context cleanup, rejection after exit, nested sessions, token changes and cross-thread calls. Parent keeps existing behavior; retry/deadline policy unchanged. RPC benchmark measures the new public API.

## 0.1.10 — candidate

- Added a synthetic gRPC loopback benchmark of the actual read-only SDK adapter: per-call channel versus reused channel, latency median/P95/P99, CPU, sequential throughput, RPC/channel counts and closure checks. Production transport unchanged; CI measurements have no speed threshold.

## 0.1.9 — candidate

- Raised setuptools minimum to 84.1.0 across build/runtime/requirements/bootstrap/scaffold after two unique advisories for 79.0.1. Reaudit required.
- Added separate Windows/Linux Python 3.14 CI and isolated pip-audit scanning of installed distributions. Skipped packages, snapshot mismatch and advisory-service failure are distinguished; no automatic upgrades.

## 0.1.8 — candidate

- Bootstrap uses requirements-dev.txt instead of a separate pytest pin; missing file and identical roots are rejected before execution.
- Scaffold rejects invalid Python identifiers, reserved Windows devices, conflicting names and trailing separators. Added negative tests and actual disposable-directory bootstrap in CI.

## 0.1.7 — candidate

- Four read-only adapters use generated unary services and request objects in SDK 1.49.3 instead of deprecated services. Public calls and custom client_factory contract remain unchanged.
- Expanded populated loopback tests for accounts, operations, positions, portfolio, prices, candles, exact Decimal and read-only boundary. SDK pin unchanged.

## 0.1.6 — candidate

- Fixed FindInstrument contract: short records are no longer treated as full cards. After UID selection, one GetInstrumentBy runs on the same channel.
- Ambiguity candidates use InstrumentCandidate without unconfirmed currency or tick size. Full-card UID, ticker and class are checked; actual protobuf response tests added.

## 0.1.5 — candidate

- The default transport uses four unary services of the pinned SDK without invoking Client.__enter__ or setting up its Sentry error hub.
- Configurable RPC deadline (10 seconds by default); built-in gRPC retries disabled, devkit UNAVAILABLE retries retained. Custom client_factory remains supported.
- Added real loopback gRPC tests with synthetic requests. This does not establish absence of all third-party telemetry or live broker acceptance.

## 0.1.4 — candidate

- Removed the quadratic scan of matching ticker records: one pass with a UID index, followed by sorting only ambiguous candidates.
- Preserved conflicting-metadata errors, invalid-record validation precedence and candidate order. Added synthetic regression tests.

## 0.1.3 — candidate

- Excluded token and account ID from Settings repr/str without changing API fields.
- Doctor excludes raw exceptions and local paths, retains the failure stage and known gRPC status, and sanitizes records from the known SDK logger during the CLI call.
- Added negative tests with synthetic secrets. Third-party SDK telemetry remains a separate task.

## 0.1.2 — candidate

- Russian became the primary documentation language; aligned English versions, navigation, roadmap and maintenance guidance were added.
- Generated projects now include README and architecture in both languages.
- Added documentation coverage, local link and bilingual template checks.

## 0.1.1 — 2026-11-03

### Added

- exact broker-ID validation and immutable account-scoped read-only client;
- canonical instrument metadata lookup and ambiguity-safe ticker resolution;
- bounded operation pagination with cursor-loop detection;
- engineering decisions and dated official T-Invest contract snapshot;
- Rust engineering guide covering transferable practices and SDK support boundaries;
- canonical Apache-2.0 license text matching the package metadata.
- SDK `1.49.3` is installed from its exact upstream GitHub source commit with a pinned archive SHA-256 while the official package registry is unavailable.

### Fixed

- project scaffold creation test no longer starts online dependency bootstrap; bootstrap behavior remains covered separately with fake runners.

### Safety

- account scope exposes only read-only account operations and never selects the first account implicitly;
- incomplete operation history raises a dedicated error instead of returning a partial list.

## 0.1.0

### Added

- application-owned positions and portfolio snapshot models;
- mapping for positions and portfolio API responses;
- read-only positions and portfolio client operations;
- historical candle model, mapping and client support;
- repository line-ending policy through `.gitattributes`;
- `tinvest-devkit doctor` environment and API readiness diagnostics;
- `tinvest-devkit new` project scaffolding;
- automatic generated-project bootstrap;
- optional bootstrap without Git initialization;
- optional scaffold-only mode;
- architecture, development, security and troubleshooting documentation.
- initial reusable package, `.env` configuration, account discovery, paginated operation history, last-price loading and security positions;
- application-owned models, exact `Decimal` conversion, bounded transient gRPC retry, unit tests, read-only boundary, starter examples and security documentation.

### Changed

- expanded `TInvestReadClient` beyond the initial account, operations, last-price and security-position functionality;
- expanded application-owned mapping for positions, portfolio and historical market data;
- added account-ID resolution for account-specific client methods;
- expanded regression coverage for client, mapping, doctor, scaffold and bootstrap behavior;
- updated public documentation to match the current CLI and read-only API surface.

### Safety

- generated projects create `.env.example` but never a real `.env`;
- generated projects do not copy credentials from the devkit repository;
- doctor output hides token values;
- the public broker client remains intentionally read-only.

### Validation

Current local development checkpoint:

- Python 3.11.15;
- `t-tech-investments==1.49.3`;
- full regression: 61 passed;
- `compileall`: OK;
- `git diff --check`: OK;
- real doctor smoke test: READY;
- real temporary generated-project bootstrap: OK.

The test count is a snapshot of the current development state and is not a permanent contract.
