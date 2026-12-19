# Trading terminal foundation

[Русский — оригинал](TERMINAL_PLATFORM.md) | [English](TERMINAL_PLATFORM.en.md)

The primary goal is a reusable developer toolkit for custom applications, platforms, integrations, analytics and automation using T-Invest. A trading terminal is one consumer, not the product itself. Prefer composable modules, stable public contracts and consumer examples. Offline execution and opt-in sandbox components exist; production execution is excluded.

Owner decision 2026-12-16: develop the devkit as a reusable core for custom trading, monitoring and audit terminals. Baseline main 0.1.38, 59f914e, 5/5 workflows PASS. This is a plan, not a claim of full readiness or API coverage.

## Boundaries

- TInvestReadClient and its transport stay read-only; do not add trading mutations or change existing consumer behavior.
- Separate execution module with explicit mode and separate permissions; no submission capability by default. Offline models/simulator first, then isolated sandbox. Do not implement or enable production without a separately verified contract, acceptance and owner authorization.
- UI, strategies and application accounting remain in consumers. Core provides its own models, adapters and testable contracts; trading availability is not uniform across instruments.
- Keep SDK 1.49.3 pinned until provenance/SCA blockers are resolved. Check methods on exact pin; distinguish current portal from available SDK.

## Implementation queue

| ID | Area | Status / criterion |
|---|---|---|
| TDK-TERM-01 | Book and trading status | DONE for synthetic: PR #60, 548 tests/OS, 5/5 workflows, Linux egress 48/48; live separate |
| TDK-TERM-02 | Catalog/reference data | PARTIAL: PR #61/#65/#67–71 merged; main 7208101 5/5 PASS, 643 tests/OS. GetAssets with 11 filters, OptionsBy, TradingSchedules, GetFuturesMargin, offline valuation, corporate actions, specialized cards and indicatives. 0.1.57 candidate: GetAssetBy for clearing certificates; READY: remaining reference fields; live coverage separate |
| TDK-TERM-03 | Market tape/history | PARTIAL: PR #63/#64 merged, 596 tests/OS, 5/5 candidate workflows; GetLastTrades, GetClosePrices, offline CSV; 0.1.59 offline ZIP; 0.1.60 candidate: HTTPS annual candle GetHistory; 0.1.71 candidate SQLite candle/trade ZIP history; 0.1.72 candidate HTTPS daily trades CSV/ZIP and catalog; READY: completeness separate |
| TDK-TERM-04 | Account audit | PARTIAL: durable order/stop observations, typed restart and metadata validation (#108, #121, #124, #126); live account and completeness unverified. |
| TDK-TERM-05 | Streams | PARTIAL: public streams and bounded recovery; private journal, typed restart and batch reconciliation (#109–119); live delivery and gap completeness unverified. |
| TDK-TERM-06 | Offline execution | PARTIAL: offline cash share/ETF execution, durable journal and price-band checks (#100); no live execution. |
| TDK-TERM-07 | Sandbox execution | PARTIAL: opt-in sandbox unary adapter, basic stops and read-only uncertain command inspection (#103–107); live acceptance separate. |
| TDK-TERM-08 | Production | BLOCKED: SDK/account permission verification, explicit enablement, risk limits, intent journal, kill switch and uncertain outcome reconciliation; separate manual acceptance, never CI |
| TDK-TERM-09 | Terminal consumer | PARTIAL: 0.1.79 candidate deterministic offline CLI example with preview, explicit local confirmation and replay. UI remains outside core. |

## Contract control

Separate command and exchange order states; store intent ID, request ID and exchange ID separately. Instrument flags are not account authorization or execution guarantees. Reuse UUID for reconciliation only according to actual idempotency contract; do not apply read retry to mutations. Validate ordering and recovery according to protocol. Do not promise exactly-once. No secrets/private data in Git/CI.

Primary sources for verification: [exact marketdata.proto](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/protos/t_tech/invest/grpc/marketdata.proto), [exact generated adapter](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/t_tech/invest/grpc/marketdata.py). Current T-Bank portal is search-indexed; direct opening of individual pages in research environment not confirmed; do not transfer new fields to old SDK without checking.

## Catalog and options

GetAssets is not a list of authorized trading orders. `CatalogScope.BASE` requests the base set and `ALL` the expanded set; a request is not a completeness guarantee. The 11 CatalogKind values match the exact SDK enum. Nested instruments and links are retained without N+1 RPCs, including references outside the returned set. OptionsBy accepts an asset UID (not instrument or position UID); the response contains the underlying position UID. When supplied, the expected position UID is checked; the response does not attest the requested asset UID. Source: [exact instruments.proto](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/protos/t_tech/invest/grpc/instruments.proto).

## Read-only order audit

`AccountReadScope.get_active_orders()` calls GetOrders without history filters. `get_order_state()` requires an exact ID, `OrderIdKind.EXCHANGE` or `REQUEST`, and an explicit price kind (default CURRENCY); checks the corresponding response identity. `get_active_stop_orders()` requests ACTIVE without time bounds. The model's account ID is request context, not broker response attestation. MoneyValue values retain separate currencies; lots are not converted to units. SDK conversion loses presence for some fields: defaults, timestamps and trailing data do not establish presence. Do not sum fills with operations without reconciliation. Full history, reports, live token permissions and reconciliation remain open.

Pinned contracts: [orders.proto](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/protos/t_tech/invest/grpc/orders.proto), [stoporders.proto](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/protos/t_tech/invest/grpc/stoporders.proto). Do not transfer fields from newer versions without verification.

## Trade tape and session closes

GetLastTrades guarantees only the last hour of history, not completeness of arbitrary historical windows. Client limits window length to one hour, requires timezone-aware datetimes and converts to UTC; the broker determines actual availability. Preserve event order and multiplicity, no deduplication: pinned Trade has no unique ID. The current portal lists price_currency but pin 1.49.3 does not, so currency is not inferred. GetClosePrices takes explicit UIDs, at most 100 per call (local policy, not an asserted API limit); empty input never calls the server because it means the entire market there. Missing UIDs are reported separately; evening-session price and time remain separate and do not establish freshness. SDK-decoded zero/timestamp values do not prove field presence. Quotations are not cash amounts; close prices may not apply to OTC. Sources: [GetLastTrades](https://developer.tbank.ru/invest/api/market-data-service-get-last-trades), [GetClosePrices](https://developer.tbank.ru/invest/api/market-data-service-get-close-prices), exact marketdata.proto above.

## Historical archives

The [historical data service](https://developer.tbank.ru/invest/services/history-md/head-history-md) supplements GetLastTrades with daily trade and annual minute-candle archives. Coverage is incomplete; 404 does not establish no trading. Documented download limit is 30 files/min per IP. `history_csv.py` reads caller-provided TextIO (UTF-8, newline=''), never opens network/disk. `history_zip.py` accepts caller-provided seekable BinaryIO: `iter_zip_trades` (one CSV) and `iter_zip_minute_candles` (up to 366 CSVs); ordinary single-disk non-ZIP64 stored/deflated ZIP, no disk extraction. Local budgets: 128 MiB ZIP, 512 MiB total uncompressed size, 1 MiB central directory, global row budget. Unsafe/duplicate names and special files are rejected. Directory order is retained; sorting and coverage are not guaranteed. Trades: exact CSV header and seven fields; candles: seven semicolon-delimited fields without header, optional trailing semicolon. Preserve exact UTC strings to avoid sub-microsecond loss, Decimal prices, lot volumes and unsplit ticker/class_code. Local defaults: 4096 chars per line and 1 million rows. Consumer must fully consume iterator within its transaction; yielded rows do not establish validation of the whole archive. Empty CSV does not establish no trading. Actual files and coverage remain unverified.

## Schedules and futures reference parameters

`get_trading_schedule(exchange, from_, to)` requires an explicit venue and timezone-aware window up to seven days; API supplies current/future schedules only, no completeness promise. Missing venue means exchange_returned=False; missing interval does not prove closure. SDK converts absent Timestamp to epoch; for contemporary trading schedules treat epoch as unknown time, not evidence of field absence. Preserve legacy fields and arbitrary interval types, do not infer current trading availability. Instrument has optional exchange and asset_uid to identify the venue and associated asset. An instrument's asset_uid is not necessarily the underlying asset UID of a derivative; establish underlying asset identity separately for OptionsBy. `get_futures_margin(uid)` retains separate Decimal buy/sell collateral and currencies, price step and step value; UID is request context, not response attestation. Do not infer step currency from collateral or account-specific margin/permissions. Sources: [schedules](https://developer.tbank.ru/invest/api/instruments-service-trading-schedules), [margin](https://developer.tbank.ru/invest/api/instruments-service-get-futures-margin), pinned instruments.proto and _grpc_helpers.py. Live separate.

GetOrderState retains `requested_price_kind` as request context, not proof of units for every response field. GetOrders lacks price_type: context None. Do not treat every MoneyValue as cash: units depend on field, instrument and method. See [units table](https://developer.tbank.ru/invest/intro/developer/table_order_currency).

## Bond and currency cards

`get_bond_card(uid)` and `get_currency_card(uid)` use BondBy/CurrencyBy and validate UID. Bond nominal and initial nominal keep their own currencies, separate from settlement currency and aci_value; epoch maturity/call dates are unknown. Currency nominal (quoted unit size) and iso_currency_name are retained. Do not infer per-security accrued coupon from per-lot coupon; sources describe distinct coupon contexts. Valuation needs a separate contract: quote units, lot, FX for different nominal/settlement currencies, accrued coupon basis; a card does not prove freshness or trading permission.

## Offline quotation valuation

valuation.py does not accept an entire order model or infer units from the MoneyValue name. Caller explicitly supplies cash per security (shares/ETFs), cash per nominal_units (currency), percent of nominal (bond), or futures points. Securities = lot_size × lots. Currency: price / nominal_units × quantity. Bond: price_percent / 100 × nominal_per_security × quantity; if currencies differ, explicit settlement currency units per nominal currency unit. Accrued coupon must be supplied separately per lot in settlement currency; unknown accrued gives dirty=None, explicit zero allowed. Raw aci_value is never inserted automatically. Futures: price_points / min_price_increment × tick_value_per_contract × contracts, not collateral or cash flow. Caller establishes tick-value currency; no inference from collateral currency. Sources: [market formulas](https://developer.tbank.ru/invest/services/quotes/faq_marketdata/), [points](https://developer.tbank.ru/invest/intro/useful-info/points), [per-lot accrual](https://developer.tbank.ru/invest/services/orders/head-orders/).

Inputs are finite Decimal, at most 38 digits and exponent -18..18, positive integral quantities through int64, three ASCII-letter currencies. Fraction retains exact intermediates; Decimal output has 50 significant digits ROUND_HALF_EVEN and inexact flag, independent of external Decimal context. This is an estimate, not settlement-currency rounding. Input observation time/consistency, fees, taxes, live FX, execution, permissions, collateral and other classes remain outside this module.

## Corporate actions

`corporate_actions.py` retains coupon calendars (coupon_date filter), dividends (record_date) and bond events (broker-defined period, explicit coupon/call/maturity/conversion kind). Local window cap: 366 days, not an asserted API limit. UTC; epoch dates are unknown. Coupon can validate a previously known FIGI; Dividend has no instrument identity. BondEvent checks UID or an alternate ID verified explicitly by caller; event type must match request. Preserve raw operation_type (string in SDK 1.49.3), cancelled dividends, actual/planned payment dates, per-security and aggregate amounts and row multiplicity; no cross-method deduplication. Empty result does not prove no payments; SDK zero values do not prove presence. No account credit or payment guarantee. Source: [instrument methods](https://developer.tbank.ru/invest/services/instruments/methods) and pinned instruments.proto.

## Share, fund and future cards

ShareBy/EtfBy/FutureBy by UID retain share type, issuance sizes, fund commission, share count, focus and rebalancing, futures underlying parameters, settlement type, trading/expiry dates, buy/sell collateral and tick value. InstrumentReference adds defaulted fields for compatibility: real settlement venue, required_tests, short_enabled, for_iis, blocked_tca, first candles. Future has no asset_uid in pin: None, while basic_asset_position_uid is separate. Fixed commission is not total fund expense, collateral is not actual account margin, flags do not guarantee execution. SDK defaults do not prove presence. [Methods and types](https://developer.tbank.ru/invest/services/instruments/methods), pinned instruments.proto.

## Options, structured notes, DFA and indicatives

OptionBy reuses OptionContract from OptionsBy. StructuredNoteBy preserves nominal, observation terms, underlyings, barrier and typed yields, not payoff evaluation. DfaBy returns DfaResponse directly, Dfas a list. Pin 1.49.3 lacks FIGI, class_code or trading_status in DfaResponse even though the current portal includes some newer fields; do not invent them. Forecast ranges, accrual and coupon remain raw Quotation, not guaranteed returns. Indicatives retains index constituents and percentage weights without normalization, no lot, min_price_increment or api_trade_available_flag. Lists validate nonempty top-level UIDs and reject duplicates, retain nested multiplicity. Reference flags do not attest account rights or execution. [Types and methods](https://developer.tbank.ru/invest/services/instruments/methods) and exact pin. Clearing certificates remain catalog/general card; no specialized method confirmed.

## Derivatives balances

GetPositions returns separate securities, futures and options arrays. PositionsSnapshot retains them separately; balance and blocked quantity are Decimal without summation or lot inference. Negative balance allowed; no trade availability or sign inference from blocked. SecurityPosition additionally retains position_uid, class_code and exchange_blocked; OptionsPosition has no FIGI in pin. get_security_positions is a compatible projection of one validated snapshot, without separate mapping logic. Direct GetPositions also requires matching returned account_id. limits_loading_in_progress means balances may be incomplete; empty arrays do not establish absence of positions. [Operations methods](https://developer.tbank.ru/invest/services/operations/methods) and pinned operations.proto.

SDK 1.49.3 exports legacy PositionsResponse/PositionsSecurities from schemas.py alongside generated grpc.operations types. Transport uses the latter. For explicitly supplied legacy models missing class_code is None, not an invented class. Tests distinguish legacy fixture and actual protobuf → grpc.operations conversion; missing futures/options arrays are not replaced with empty lists.

GetWithdrawLimits: `get_withdraw_limits(account_id=...)` and `AccountReadScope.get_withdraw_limits()` preserve immutable money, blocked and blocked_guarantee arrays with Decimal values and currencies without subtracting them. Response has no account_id; requested_account_id is request context only. An empty array does not prove a zero balance. Source: [GetWithdrawLimits](https://developer.tbank.ru/invest/api/operations-service-get-withdraw-limits) and exact pinned operations.proto. Live separately.

## Additional portfolio fields

`PortfolioPosition` preserves `class_code`, `current_nkd`, `average_position_price_pt`, `var_margin` and `var_margin_settled`; money fields retain their own currency, points remain a quotation. `virtual_positions` is a separate array, never merged into physical holdings or used to derive total value. The SDK may decode an absent expiry as epoch; it is represented as None. Fields absent in the legacy adapter map to None; empty arrays and decoded zeros do not prove completeness or field presence. Pin 1.49.3 lacks total_var_margin and total_var_margin_settled. Direct calls and AccountReadScope validate returned account identity. Source: [exact operations.proto](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/protos/t_tech/invest/grpc/operations.proto); live acceptance separate.

### Annual candle download

`history_download.download_minute_archive(uid, year, token=...)` is an explicit GET to `/history-data` on fixed `invest-public-api.tbank.ru`, following the indexed official GetHistory contract. Read-only token only, no redirects, proxy discovery, retries or broker RPC connection. Python/platform trust with hostname validation, no TLS key logging initialization. The temporary file is yielded only after complete ZIP/CSV/UID validation; SHA-256 identifies received bytes, not provenance. Stream closes on context exit. Socket timeout is 10 seconds per blocking operation, not a total or DNS deadline. 404 and 429 are distinct HTTP errors; callers enforce shared IP limits. Requested year is context, not evidence of coverage or exchange calendar; trade download and real archive verification are separate.

### Broker report — read an existing task

`TInvestReadClient.get_broker_report_page(task_id, page=0)` returns one checked page; `get_broker_report(task_id)` checks contiguous responses starting at page 0, stable itemsCount/pagesCount, identical task_id and exact row total (up to 100 pages / 100,000 rows). Official page descriptions conflict: require zero-based responses, permit count or last index only with consistent totals; mismatch fails rather than returning partial success. All 27 pinned protobuf fields, separate Decimal and currency, absent messages None, UTC seconds/nanos without rounding, no deduplication. Task ID is not account attestation (response lacks account_id), so no AccountReadScope method. Only get_broker_report_request oneof, no generation, polling or trading mutations. Actual account coverage not established. [Official contract](https://developer.tbank.ru/invest/services/operations/methods); live separately.

### Report generation — separate opt-in

`report_tasks.request_broker_report(settings, account_id=..., from_=..., to=..., confirm=True)` uses the pinned TLS and unary deadline. Checks one exact account in GetAccounts, timezone-aware UTC dates and local 31-day bound (not a broker limit claim). Invokes generate_broker_report_request once at application level, no automatic retry or polling. ReportTaskNotSubmitted means generation RPC was not invoked; ReportTaskUncertain means attempted but not acknowledged, do not automatically repeat. Task ID acknowledges a task, not report readiness. No trading actions. Live validation requires separate authorization; empty sandbox does not establish coverage.

### Offline trade comparison

`reconciliation.compare_report_trades(report, operations)` groups exact nonempty trade IDs only, preserving every report and operation index, duplicates, unmatched and missing IDs. Unique pairs compare FIGI, raw quantity/price, currency and available exact UTC time; different currencies are not compared numerically, nanos beyond datetime precision and missing fields are explicitly unavailable. EQUAL_OBSERVED_FIELDS is only equality of supplied observations; shared ID semantics, units, legacy SDK field presence, account and coverage are not established. No commission sums, fuzzy matching or account mutations. [Operations service caveats](https://developer.tbank.ru/invest/services/operations/operations_problems): trade/operation IDs may differ across services.

### Limited order history

`AccountReadScope.get_orders_in_window(from_=..., to=..., statuses=(OrderStatus.FILL, ...))` sends GetOrders advanced_filters in UTC. The broker limits completed/cancelled orders to today, <=1 hour and 100 records; broker day boundary is not inferred locally. At 100+ rows OrderWindowLimitError requires narrowing the window; fewer than 100 do not establish coverage. Checks exact wire timestamps including nanos, status, identities and duplicates. OrderSnapshot/OrderFill retain microsecond datetime plus raw nanos and missing nested message ledger (None on legacy SDK path); default zeros do not establish presence. No trading actions. [Official limits](https://developer.tbank.ru/invest/services/orders/faq_orders). Durable storage/streams separate.

### Last-price stream

`market_stream.open_last_price_stream(settings, (uid,), duration_seconds=60)` is a context manager, one server-side RPC, no SDK Client. Up to 100 UIDs, 100,000 inbound messages and 3600 seconds per RPC; ping 5–60 seconds (conservative local range). Single-thread pull, no app queue/background worker; gRPC internal buffers separate. All UIDs acknowledged before prices, exact Decimal and UTC seconds/nanos; price not necessarily currency. EOF, error or exhausted budget is explicit interruption; exit cancels RPC and closes channel. Deadline is total RPC lifetime, not watchdog. No automatic recovery, snapshot, freshness or coverage guarantee. After interruption old data may be stale. [Contract](https://developer.tbank.ru/invest/services/quotes/marketdata) and [ping](https://developer.tbank.ru/invest/intro/developer/stream); live separately.

### Order book stream

`market_stream.open_order_book_stream(settings, (uid,), depth=20, book_type=StreamBookType.ALL)` — one fixed stream, depths 1/10/20/30/40/50 and explicit EXCHANGE/DEALER/ALL. Verify UID, depth and source on acknowledgement and snapshot, is_consistent, level counts, price presence and nonnegative lots. Absent limits None; timestamps retain nanos. Inconsistent book terminates with error, never returned as usable; opening a new stream and obtaining a fresh snapshot is the consumer's responsibility. No gap-free or freshness guarantee. [Contract](https://developer.tbank.ru/invest/services/quotes/marketdata).

### Trade and candle streams

`open_trade_stream` uses TradeSource; ALL permits EXCHANGE/DEALER events. Anonymous trades have no unique ID; identical messages are not deduplicated. Open interest is not requested. `open_candle_stream` uses StreamCandleInterval (13 values), CandleRequestSource (EXCHANGE=1, INCLUDE_WEEKEND=3) and CandleEventSource (EXCHANGE=1, DEALER_WEEKEND=2); distinct enums checked on wire. waiting_close is a subscription filter, not evidence of finality; no is_complete in stream message. OHLC and nonnegative volumes checked; volume_buy/sell kept separate with no sum assumption. last_trade_ts retained if present. All four streams share a bounded TLS RPC, no implicit retries, completeness or continuity guarantee. [Contract](https://developer.tbank.ru/invest/services/quotes/marketdata).

### Trading status stream and local lifecycle

`open_trading_status_stream` subscribes to Info, returns exact UTC seconds/nanos, raw numeric status and only the limit/market flags actually present in the pinned stream message. Does not fabricate api_trade_available or establish trading permission. All five streams expose state: SUBSCRIBING until complete ack, ACKNOWLEDGED after ack, CLOSED after closure or observed failure; local iterator state, not remote health, freshness or coverage. Ping is not freshness. An unread disconnect may leave ACKNOWLEDGED until next(). Automatic recovery and fresh snapshot separate.

### Bounded price and order-book recovery

`market_recovery.open_recovering_last_price_stream` / `open_recovering_order_book_stream`: opt-in, 3 RPCs by default, max 5, 1/2/4/8-second backoff. Old channel closed before SnapshotSessionGap; retrying=True means the next next() may reopen, not background work. EOF/DEADLINE_EXCEEDED/UNAVAILABLE permit retry with unchanged TLS; protocol, authorization, message budget and other statuses do not. After final gap the next next() raises. Each event tagged by generation; invalidate all previous snapshots on gap, new ack is not freshness. First new price/book is an observation, not historical gap filling. No total wall-clock guarantee (consumer controls iteration). [Guidance](https://developer.tbank.ru/invest/intro/developer/stream).

### Snapshot view — local snapshot age policy

`snapshot_view.open_last_price_view` / `open_order_book_view`: pull from bounded recovery, read(uid, max_age_ns=..., price_type=1/2 for prices). Keep latest observation per UID/source in current generation only. Gap/close invalidate all; ack/ping never refresh age. Age max(nowUTC - marketUTC, age_at_receipt + monotonic_elapsed), no float. Future timestamp, conflict (older or equal time with different data), negative monotonic delta and exceeded limit return status without value; conflict clears only on strictly newer observation/new session. Unknown price type remains in the raw event, not a usable snapshot. Identical duplicate does not refresh receipt. OBSERVED_WITHIN_AGE_LIMIT is local age-policy observation only, not freshness/coverage/execution guarantee. Unread disconnect is not detected; consumer must keep pulling and call read on every evaluation. No network except explicit subscription.

### Local archive history store

`history_store.open_history_store(path)` takes an explicit dedicated trusted local SQLite file (not network storage). `import_zip(stream, kind=ArchiveKind.TRADES/MINUTE_CANDLES, expected_uid=...)` copies up to 128 MiB to a temporary file, hashes and parses the same bytes; all rows/metadata commit in one transaction only after full validation. SQLite DELETE rollback journal, FULL synchronous, foreign_keys ON, app/schema identity and exact tables; no foreign schema, WAL or automatic migration. Same SHA-256/UID/kind returns existing batch after count/ordinal verification; different ZIPs are never deduplicated. Decimal TEXT, exact UTC strings, int64 lots, up to 1,000,000 import rows; read_page <=10,000, get_batch checks count/ordinals. Batch does not establish period coverage; SHA does not authenticate provider. No network, tokens, accounts or stream storage. Trusted filesystem protection/backups are consumer responsibility. [SQLite atomic commit](https://sqlite.org/atomiccommit.html).

### Public trade history and catalog

`download_trade_archive(ticker_class_code, day, expected_uid=...)` uses documented GET /history-trades/YYYY-MM-DD?instrumentId=ticker_class_code without a token. Actual bytes and strict CSV/ZIP contract, not filename; every row matches the explicit UID. No redirect/retry, same TLS and budgets; 404/429 are explicit HTTP errors. Caller owns 30 files/min/IP aggregate limit; one call is one request. Requested trading day is not equated to UTC row date. `store.import_trade_archive(receipt.stream, expected_uid=...)` accepts raw bytes, preserves SHA-256 and all rows atomically. `store.list_batches(kind=..., instrument_uid=..., after_id=..., limit=...)` is a metadata catalog by ID, not a whole-DB snapshot or coverage check; get_batch verifies batch count. Source: https://developer.tbank.ru/invest/services/history-md/head-history-md. Live separate.

### Private order and execution streams

`account_stream.open_account_order_stream(settings, account_id)` and `open_account_trade_stream` use one explicit account, read-only. Ack OK with exactly that account; foreign account, incomplete/failed acknowledgement and unexpected payload terminate RPC without exposing error detail. OrderStateStream: ordinary and stop orders, reported_order_id (may be internal/exchange), order_request_id, trade_order_id and stop_order_id distinct. Do not apply unary status model to stream. OrderTrade.quantity is pieces, not lots; repeated events/rows not deduplicated. Preserve optional/presence, raw enums, currency-bearing MoneyValue, Quotation and nanos; private model repr omits data (explicit field access remains private). No automatic logging or persistence. Shared market_stream budgets/TLS, no reconnect or coverage guarantee; separate reconciliation after gap. [Contract](https://developer.tbank.ru/invest/services/orders/methods), [behavior](https://developer.tbank.ru/invest/services/orders/orders_state_stream). Live separate.

### Offline execution (first bounded model)

`offline_execution` imports no SDK/transport. Explicit SHARE/ETF cash terms only, currency quote, lot_size and tick_size; no futures/bonds/options/margin. OrderIntent has separate canonical nonzero intent/request UUIDs, limit DAY/FILL_AND_KILL/FILL_OR_KILL, market without price/TIF, no BESTPRICE/stops. Caller-supplied ExchangeBook with ordered levels up to 50 and UTC ns is not source/freshness proof. preview_order checks scope, enabled (default false), age, tick, max lots, long lots, gross and cash+fee reserve; integer nanos, per-piece price × lot_size × lots. Limit reserves whole quantity at limit or higher visible gross; insufficient visible market liquidity rejects. DAY remainder not modeled, FAK/FOK explicit model cancellation. No fees/ACI/margin requirements/queue/latency modeling; caller supplies fee_reserve, per-order limits are not portfolio limits. OfflineSimulator.confirm recomputes exact input SHA-256, not signature or authorization; identical request returns record, conflicting IDs reject. Bounded in-memory journal, not durable ledger; no token/network/real trading. [Contract](https://developer.tbank.ru/invest/api/orders-service-post-order), [sandbox differences](https://developer.tbank.ru/invest/intro/developer/sandbox).

### Durable offline audit journal

`simulation_journal.open_simulation_journal(path)` is a separate trusted local SQLite file (not market history), DELETE/FULL, exact schema/application_id. confirm recomputes offline preview and checks approved_digest; BEGIN IMMEDIATE and unique intent/request UUIDs store only IDs, input digest, canonical result JSON (Decimal integer nanounits) and result SHA-256. Exact replay after close/restart returns same result; same ID with different inputs/results rejects. SQLite serializes independent connections. list_records is bounded keyset audit, checks SHA/canonical JSON. No raw account_id, tokens, full book or limits stored, so replay needs original inputs; not a trading mutation journal, signature or tamper resistance against malicious DB edits. No auto-delete/migration; consumer owns backup and local file permissions. [SQLite atomic commit](https://sqlite.org/atomiccommit.html).

### End-to-end offline scenario from snapshot view

`offline_market_adapter.preview_from_book_view(view, intent, instrument, limits)` reads anew an already-open `open_order_book_view(..., book_type=StreamBookType.EXCHANGE)`, does not start network or consume events. Consumer keeps pulling; MISSING/GAP/CLOSED/EXPIRED/CONFLICT and other sources reject. Explicit cash terms/currency supplied by caller, UID/account scope checked; exact market UTC ns, view age plus conservative monotonic capture time, level sorting/count. CapturedOfflineOrder contains book/as_of_ns/generation/observed_age_ns/preview; `journal.confirm(intent, instrument, captured.book, limits, as_of_ns=captured.as_of_ns, approved_digest=captured.preview.digest)` after explicit confirmation is historical simulation only. Saved capture is not current permission/freshness; read anew for new observation. For limit orders, reported `limit_down`/`limit_up` (price per piece) are checked, including equality at the boundary; a missing bound is neither zero nor evidence of availability. Invalid reported bounds and out-of-band prices reject capture. This is a local observation check, not part of the pure cash model, v1 digest or durable replay; market orders are unchanged. No real fill guarantee. [Bounds contract](https://developer.tbank.ru/invest/intro/intro/orders_details). Journal schema unchanged.

### Sandbox observation validation

`sandbox_observation.reconcile_order` validates caller-normalized order observations against the explicit intent and previous observation. It checks account, request, instrument, side, quantity, stable exchange ID, cumulative fills and terminal consistency. A missing observation returns None and does not establish rejection or cancellation. The caller must retain prior evidence. This pure helper does not map SDK messages, identify the endpoint, send commands or resolve uncertain command outcomes. Unknown broker statuses must not be coerced into supported statuses. No live verification has been performed. [Sandbox state contract](https://developer.tbank.ru/invest/api/sandbox-service-get-sandbox-order-state).

### Offline consumer example

Run `python examples/offline_terminal.py` from the repository after installing the package. The example uses synthetic data and prints a digest. To record the exact preview locally, rerun with `--journal PATH --confirm-digest DIGEST`. Repeating the same inputs reuses the record. Use a dedicated trusted SQLite file. The digest is a consistency check, not authorization. No broker connection, credentials or trading commands are used.

### Local sandbox command journal

`open_sandbox_command_journal` opens a dedicated trusted SQLite file. Prepare an exact SandboxCommand, then claim it before any external dispatch. A successful claim commits DISPATCHED once; after a crash this means the command may have been sent. UNKNOWN cannot be claimed again. Explicit ACKNOWLEDGED or REJECTED requires a caller-supplied evidence digest and is terminal. Acknowledgement does not establish order fill or cancellation. The caller must retain the original command and validate broker evidence independently. Only a command hash, request ID, state and evidence hash are stored. Hashes are not authentication or encryption. This helper provides no transport, endpoint verification, risk authorization or automatic retry. Reconcile uncertain outcomes using independently verified broker evidence; a missing order is insufficient. No live verification has been performed.

### Opt-in sandbox adapter

`open_sandbox_client(token=..., enabled=True)` opens only the fixed sandbox TLS endpoint, with SDK-pinned roots, bounded deadlines and gRPC retries disabled. Never put tokens in source or logs. `execute` requires the exact command digest and a dedicated command journal. Cancel requires a matching active observation. Replace is limited to an unfilled DAY limit order with the original intent and a new identity; partial replacement is unsupported. Responses are checked for identity and recorded as command acknowledgements. Errors after claim leave UNKNOWN or DISPATCHED and must be reconciled without resending. `get_order_state` requires an explicit ID kind and returns a normalized observation; account is request context. No automatic risk approval, production endpoint, stop orders or live verification is provided. Use synthetic tests first and obtain separate owner authorization for any live sandbox check. [Sandbox contract](https://developer.tbank.ru/invest/intro/developer/sandbox/methods).

### Basic sandbox stops

`execute_stop` supports stop-limit, stop-loss and regular market take-profit with explicit good-till-cancel or UTC expiry. Trailing and margin orders are excluded. The same durable journal and exact command digest protect submit/cancel. Cancel requires an active matching stop target. Stop IDs differ from child exchange order IDs. `get_stop_orders` accepts explicit SDK status 1–5, and historical queries require a window of at most 31 days as local policy. Account identity is request context. List absence cannot prove rejection; no automatic retry or live acceptance. [Stop contract](https://github.com/Invest-SDK/invest-python/blob/5b3bcca6af9d3a4e0bc347261ee6f6493acfe814/protos/t_tech/invest/grpc/stoporders.proto).

### Assess uncertain command effects

`sandbox_assessment.assess_command` compares independently obtained observations for submit, cancel and replace. It distinguishes observed orders, cancellation, replacement, conflicts and inconclusive evidence. A matched rejected order is still an observed order. A cancelled target does not prove which actor cancelled it; an observed replacement does not prove atomicity. The helper never changes the journal or resends. Stop lists do not expose the request ID in the pinned StopOrder, so uncertain stop submissions require independent manual evidence. Missing rows never prove rejection.

`inspect_uncertain_command(client, journal, command, ...)` reads order state by explicit request or exchange ID for a DISPATCHED/UNKNOWN command. It returns an assessment and unavailable labels without changing the journal. Replace reads both old and new orders. Use only an explicitly opened sandbox client. A conflict or missing data requires independent review. This operation never resends.

### Durable order observations

`open_order_observation_store` stores explicitly supplied OrderSnapshot observations in a dedicated trusted SQLite file. The account is hashed for scoping; the payload omits the raw account ID but contains sensitive order and fill details. Hashes are not encryption. Identical payloads from the same source are deduplicated, so repeated observation times are not a complete polling log. Identity conflicts reject the write. Pages are ordered by local insertion ID, not broker event time. The caller supplies the observation time and source. No completeness, broker provenance or authoritative order history is established. Use separate files and retention controls appropriate to private data.

### Private stream journal

`open_account_stream_journal` records explicitly supplied private order, stop and trade events. Begin a session after a verified acknowledgement with an explicit ORDERS or TRADES kind and a local UUID. The caller must associate events with the correct stream. Identical payloads within a session are deduplicated. Mark a gap whenever the stream ends, including limits, cancellation and errors. After a crash, inspect `open_sessions` and mark the unresolved session before starting another of the same kind. A gap does not prove which events were missed. Reconcile independently using REST observations. Private payloads remain sensitive and are not encrypted; use a dedicated trusted file. No network or automatic replay is performed.

### Post-gap observation comparison

`compare_order_event` and `compare_stop_event` compare explicit private stream events against REST snapshots by account context, exchange or stop ID, instrument, direction and selected fields. Results distinguish identity conflict, differences, missing fields and equality of observed fields. Different times can legitimately differ. Equality cannot prove complete delivery across a gap. Trade comparison is described below. Live coverage remains separate.

The first order-stream message can contain a broker-internal ID before an exchange ID exists. An unequal ID with a matching request ID remains insufficient exchange-ID evidence. Without either matching ID, observations are not correlated. Conflicting request IDs remain an identity conflict.

The stop stream's `order_type` describes the child exchange order. It is compared with REST `exchange_order_type` after enum conversion. REST `order_type` describes the stop itself. Unspecified or unsupported child types remain unknown.

`compare_trade_event` compares supplied stream trades with REST fills by trade ID, explicit cash lot size and currency. Stream quantities are pieces and REST stage quantities are lots. An unmatched trade or unconfirmed order ID remains insufficient. A stream event is a subset, so REST-only trades do not prove a gap. Duplicate IDs are ambiguous. This comparison cannot establish complete delivery.

Unknown statuses and directions, including ALL as a stop status, do not establish equality. REST fill price requires known wire presence; legacy without a presence ledger remains insufficient.

`stream_batch.compare_account_batch` correlates up to 1000 rows per input by exact account-scoped IDs, preserving indices and multiplicity and identifying ambiguous and unmatched rows. It does not prove history completeness.

`journal.typed_page` restores typed events with schema and canonical JSON checks, exact Decimal and ReportTime. Account comes from checked session scope. REST snapshots are supplied separately; SQLite schema is unchanged. Hashes are not signatures.

`store.typed_page` restores OrderSnapshot with Decimal, UTC, nanos and presence ledger. Checks canonical JSON and exchange ID; another account returns an empty page. Schema unchanged. Select snapshots and events explicitly for reconciliation; stop snapshots are not stored yet.

End-to-end synthetic scenario: `python -m pytest tests/test_offline_recovery.py`. After restart explicitly mark the gap, read typed_page from both stores, select a specific REST snapshot and pass events and snapshot to compare_account_batch. Multiple snapshots of one ID are ambiguous; temporal selection remains the consumer's responsibility.

`open_stop_observation_store` stores typed stop snapshots in a separate trusted SQLite file, with exact Decimal, deduplication and bounded pages. Does not establish wire presence, completeness or provenance; account is hashed, data is not encrypted.

Typed order reads validate request ID, UID, direction and lots against indexed columns in one transaction. Raw page retains its previous contract; hashes do not establish authenticity.

Stop snapshots preserve original nanos for three timestamps and the missing message-field ledger. Legacy payloads lacking all four additional fields restore with unknown precision/presence; partial schemas are rejected.

Optional stop comparison: comparable_prices and comparable_creation_time default to false. Caller confirms equal units and time semantics; compare Decimal/currency and exact seconds/nanos. Unknown presence excludes the field. SDK orders.proto and stoporders.proto (5b3bcca6) do not guarantee identical semantics.


## Point-in-time replay

`market_replay.replay_as_of` accepts immutable supplied events, integer UTC nanoseconds and explicit availability. Unknown availability and future events are excluded; ordering uses the maximum of event and availability time; ties retain input order. Explicit gaps are retained. Digest covers cutoff and visible sequence, not completeness or provenance. Local limits: 10,000 events and 16 MiB payload total. Historical candle timestamps alone do not establish availability. No strategy isolation, live execution or automatic archive conversion.
