# Дорожная карта

[Русский — оригинал](ROADMAP.md) | [English](ROADMAP.en.md)

Состояние на 14.12.2026. Продукт — независимый read-only Python devkit. Опубликованный релиз 0.1.1; версия 0.1.6 — кандидат до приёмки и публикации. Исходные доказательства: [отчёт аудита](DAILY_REPORT_2026-12-14.md).

| ID | Приоритет | Задача | Критерий |
|---|---|---|---|
| TDK-CI-01 | P1 | DONE: согласованный CodeQL | PR #13 и main CI/CodeQL PASS; следующие сгруппированные обновления ещё не наблюдались |
| TDK-DOC-01 | P1 | DONE: двуязычная документация | PR #15, 83 теста на каждой платформе, 28 документов в sdist, CI/CodeQL PASS на main |
| TDK-SEC-01 | P1 | DONE: защита диагностических данных | PR #16, 93 теста на каждой платформе, CI/CodeQL PASS на main |
| TDK-SDK-PRIV-01 | P1 | REVIEW: политика логов и телеметрии SDK | Стандартный unary-транспорт без вызова error hub; loopback-тесты; независимый контроль egress и политика логов остаются |
| TDK-SDK-01 | P1 | READY: проверка обновления SDK | Exact upstream diff, совместимость, сборка, regression и read-only smoke |
| TDK-RPC-01 | P1 | REVIEW: дедлайны и сбои | Дедлайн unary RPC, отключены gRPC retries; loopback-тесты; реальные RPC-метрики отдельно |
| TDK-ACCT-01 | P1 | BLOCKED: реальная приёмка нескольких счетов | Разрешённый read-only токен и сверка ответов |
| TDK-BOOT-01 | P2 | READY: надёжность bootstrap | Согласованный pytest (9.1.1 в bootstrap, 9.2.0 в requirements-dev), корректный Python package name, свежий реальный bootstrap |
| TDK-PERF-01 | P2 | DONE: поиск инструмента | PR #18, main CI/CodeQL PASS; 99 тестов на платформу; изолированный микробенчмарк в отчёте |
| TDK-INSTR-01 | P1 | REVIEW: фактический контракт InstrumentShort | Полная карточка только для единственного UID, protobuf loopback; CI требуется |
| TDK-PERF-02 | P2 | READY: измерения RPC | Cold/warm latency, P95/P99, throughput, ресурсы, безопасное переиспользование соединений |
| TDK-STACK-01 | P2 | READY: стек и SCA | Реальные версии, CVE/EOL, совместимость поддерживаемых Python |
| TDK-CLOSE-01 | P2 | BLOCKED: локальная очистка | Локальный Git, worktrees, процессы и измерения до/после; удалять только доказанно ненужное |

Не переходите на новую цель без фиксации результата текущей. Не добавляйте торговые операции, UI или стратегию в общий read-only слой. Метрики и evidence сохраняйте в отчётах; не копируйте историю в AGENTS.md.
