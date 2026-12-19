# Интеграция потребителей

[Русский — оригинал](CONSUMER_API.md) | [English](CONSUMER_API.en.md)

Поддерживаемые точки входа релиза 0.2.0, импорт из `tinvest_devkit.<module>`. Это минимальный контракт импортов, не гарантия всех сигнатур и внутреннего поведения. Существующие импорты сохраняются. Реэкспорт в корне не требуется.

| Модуль | Точки входа |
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

Аналитика: client и history; интеграции потоков: market/account streams и журналы; симуляция: offline execution; sandbox: только явное включение; создание проекта: scaffold и bootstrap. См. [архитектуру](ARCHITECTURE.md) и [возможности платформы](TERMINAL_PLATFORM.md). Production-мутации исключены. Smoke импортов проверяет собранный wheel вне checkout с проверенными зависимостями runner; не подтверждает live-связь и полную поведенческую совместимость.

CI также собирает wheel из sdist без доступа к индексу и проверяет импорты в отдельном target с проверенными зависимостями runner; это не независимая установка в чистый venv.

load_settings читает выбранный файл без изменения окружения процесса. Существующие переменные окружения имеют приоритет. Явный load_env_file сохраняет прежнее поведение с изменением окружения.

Установленный CLI: `tinvest-devkit new DemoProject --no-bootstrap` создаёт только файлы; для bootstrap укажите `--devkit-root PATH` с доверенным локальным исходным репозиторием. Bootstrap может обращаться к индексам пакетов; smoke дистрибутива проверяет только офлайн-создание и отклонение отсутствующего источника.

Пакетное сопоставление: `unmatched_snapshot_indices` содержит снимки без результата `MATCHED`. `MISSING_TERMS` идентифицирует кандидата, но не позволяет сравнить его. `MATCHED` не доказывает равенство, достаточность свидетельств или полноту.

Bootstrap проверяет имя исходного проекта и выполняет pip check перед тестами. Это не аутентификация источника и не полностью зафиксированная установка.

Ключи файла настроек следуют семантике окружения: без учёта регистра на Windows, с учётом регистра на остальных ОС. Первое вхождение в файле имеет приоритет; переменные процесса переопределяют файл даже при пустом значении.

Bootstrap требует отсутствия .venv и, если инициализация Git включена, отсутствия .git. Принудительное переименование веток исключено. Существующие окружения автоматически не удаляются.
