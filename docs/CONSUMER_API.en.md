# Consumer integration

[Русский — оригинал](CONSUMER_API.md) | [English](CONSUMER_API.en.md)

Supported entry points for the 0.2.0 release, imported from `tinvest_devkit.<module>`. This is a minimum import contract, not a guarantee of all signatures or internal behavior. Existing imports remain available. No root re-exports required.

| Module | Entry points |
|---|---|
| `client` | `TInvestReadClient`, `AccountReadScope` |
| `config` | `Settings`, `load_settings` |
| `history_store` | `open_history_store`, `ArchiveKind` |
| `market_stream` | `open_last_price_stream`, `open_order_book_stream`, `open_trade_stream`, `open_candle_stream`, `open_trading_status_stream` |
| `account_stream` | `open_account_order_stream`, `open_account_trade_stream` |
| `offline_execution` | `OrderIntent`, `CashInstrument`, `RiskLimits`, `preview_order`, `OfflineSimulator` |
| `sandbox_adapter` | `open_sandbox_client` |
| `scaffold` | `scaffold_project` |
| `bootstrap` | `bootstrap_project` |
| `stream_batch` | `compare_account_batch` |
| `stop_observation_store` | `open_stop_observation_store` |
| `order_observation_store` | `open_order_observation_store` |
| `account_stream_journal` | `open_account_stream_journal` |

Analytics: client and history; streaming integrations: market/account streams and journals; simulation: offline execution; sandbox: explicit opt-in only; project setup: scaffold and bootstrap. See [architecture](ARCHITECTURE.en.md) and [platform capabilities](TERMINAL_PLATFORM.en.md). No production mutations. Import smoke uses the built wheel outside checkout, with verified runner dependencies; it does not establish live connectivity or full behavioral compatibility.

CI also rebuilds a wheel from sdist without index access and checks imports in a separate target with verified runner dependencies; this is not an independent clean-venv installation.

load_settings reads the selected file without mutating process environment. Existing environment variables take precedence. Explicit load_env_file retains its legacy mutating behavior.

Installed CLI: use `tinvest-devkit new DemoProject --no-bootstrap` for scaffolding only, or `--devkit-root PATH` with a trusted local source checkout for bootstrap. Bootstrap may access package indexes; the installed-distribution smoke checks only offline scaffolding and rejection of missing source.

Batch reconciliation: `unmatched_snapshot_indices` contains snapshots without any `MATCHED` result. `MISSING_TERMS` identifies a candidate but cannot compare it. `MATCHED` does not establish equality, sufficient evidence or completeness.

Bootstrap checks the source project name and runs pip check before tests. This is not source authentication or a fully locked installation.

Configuration file keys follow native environment semantics: case-insensitive on Windows, case-sensitive elsewhere. First file occurrence wins; process variables override even when empty.

Bootstrap requires a fresh .venv and, unless Git initialization is disabled, no existing .git entry. It never force-renames a branch. Existing environments are not automatically removed.
