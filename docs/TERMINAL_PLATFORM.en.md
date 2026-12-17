# Trading terminal foundation

[Русский — оригинал](TERMINAL_PLATFORM.md) | [English](TERMINAL_PLATFORM.en.md)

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
| TDK-TERM-03 | Market tape/history | PARTIAL: PR #63/#64 merged, 596 tests/OS, 5/5 candidate workflows; GetLastTrades, GetClosePrices, offline CSV; 0.1.59 offline ZIP; 0.1.60 candidate: HTTPS annual candle GetHistory; READY: trade download, storage and completeness separate |
| TDK-TERM-04 | Account audit | PARTIAL: PR #62/#72 merged; 0.1.51 candidate 39b4011 5/5 PASS, 645 tests/OS. Active orders/stops and state by ID, fills and commissions, complete GetPositions arrays with account_id validation. GetWithdrawLimits in 0.1.54 candidate; 0.1.56 candidate: portfolio fields, separate virtual positions and account_id validation; 0.1.58 candidate: portfolio wire presence and missing-message ledger; 0.1.61 candidate: read existing GetBrokerReport; 0.1.62 candidate: separate explicit generation; 0.1.63 candidate: offline observation comparison; 0.1.64 candidate: GetOrders current-day filter; READY: durable order history and reconciliation semantics; incomplete report not PASS |
| TDK-TERM-05 | Streams | PARTIAL: 0.1.65 candidate fixed last-price server-side stream, checked acknowledgements, ping, bounded lifetime and TLS; 0.1.66 candidate order books with is_consistent validation; 0.1.67 candidate trades/candles; 0.1.68 candidate trading status and local state; 0.1.69 candidate bounded price/book recovery with gap/generations; READY: freshness view and durable storage |
| TDK-TERM-06 | Offline execution | READY after contract: immutable intent, UUID, exact lots/quotations, type rules, simulator, confirmation, limits and audit; no network |
| TDK-TERM-07 | Sandbox execution | WAITING: separate endpoint/token, Post/Cancel/Replace/GetOrderState, stops, partial fill, reconciliation; lost response is not rejection; no blind mutation retry |
| TDK-TERM-08 | Production | BLOCKED: SDK/account permission verification, explicit enablement, risk limits, intent journal, kill switch and uncertain outcome reconciliation; separate manual acceptance, never CI |
| TDK-TERM-09 | Terminal consumer | WAITING: example application and independent UI architecture; no GUI/OS coupling in core |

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
