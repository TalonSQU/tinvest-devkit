# Дорожная карта

[Русский — оригинал](ROADMAP.md) | [English](ROADMAP.en.md)

Состояние на 14.12.2026. Продукт — независимый read-only Python devkit. Опубликованный релиз 0.1.1; версия 0.1.18 — кандидат до приёмки и публикации. Исходные доказательства: [отчёт аудита](DAILY_REPORT_2026-12-14.md).

| ID | Приоритет | Задача | Критерий |
|---|---|---|---|
| TDK-CI-01 | P1 | DONE: согласованный CodeQL | PR #13 и main CI/CodeQL PASS; следующие сгруппированные обновления ещё не наблюдались |
| TDK-DOC-01 | P1 | DONE: двуязычная документация | PR #15, 83 теста на каждой платформе, 28 документов в sdist, CI/CodeQL PASS на main |
| TDK-SEC-01 | P1 | DONE: защита диагностических данных | PR #16, 93 теста на каждой платформе, CI/CodeQL PASS на main |
| TDK-SDK-PRIV-01 | P1 | PARTIAL: политика логов и телеметрии SDK | PR #28 и main PASS; Linux namespace/strace: 30 тестов, 21 loopback, 0 внешних назначений; Windows egress/live отдельно |
| TDK-SDK-01 | P1 | BLOCKED: проверка обновления SDK | Issue #20; адаптер request-объектов 1.49.3 принят в PR #22; официальные теги 1.55.0/1.55.1 выявлены; официальный индекс недоступен для проверки байтов, hash не подтверждён |
| TDK-SDK-PROBE | P1 | BLOCKED: получение доказательств wheel | PR #32 принят; GitHub оба TLS режима BLOCKED; локальное скачивание скрипта raw.githubusercontent.com не удалось, передана проверенная копия |
| TDK-RPC-01 | P1 | REVIEW: дедлайны и сбои | Дедлайн unary RPC, отключены gRPC retries; loopback-тесты; реальные RPC-метрики отдельно |
| TDK-ACCT-01 | P1 | BLOCKED: реальная приёмка нескольких счетов | Разрешённый read-only токен и сверка ответов |
| TDK-BOOT-01 | P2 | DONE: надёжность bootstrap | PR #23; 140 тестов на платформу, свежий bootstrap и main CI/CodeQL PASS |
| TDK-PERF-01 | P2 | DONE: поиск инструмента | PR #18, main CI/CodeQL PASS; 99 тестов на платформу; изолированный микробенчмарк в отчёте |
| TDK-INSTR-01 | P1 | DONE: фактический контракт InstrumentShort | PR #21; 115 тестов на платформу, CodeQL PASS, полная карточка только для единственного UID |
| TDK-PERF-02 | P2 | PARTIAL: измерения RPC | PR #25, 159 тестов; loopback P50/P95/P99, CPU и throughput подтверждены; TLS/live, память и конкурентные измерения отдельно |
| TDK-SESSION-01 | P2 | DONE: явная read-only сессия | PR #26; 165 тестов на каждой из четырёх комбинаций; benchmark и lifecycle PASS |
| TDK-STACK-01 | P2 | PARTIAL: стек и SCA | PR #29/main PASS, 188 тестов × 8, 24/26 Linux и 25/27 Windows без известных находок; source-only не проверены |
| TDK-LOCK-01 | P2 | DONE: фиксированные CI версии | PR #30/main PASS, 202 теста × 8, полный целевой инвентарь и ledger; сборка отдельно |
| TDK-HASH-01 | P2 | DONE: заранее закреплённые SHA-256 целевых wheel | PR #31 PASS, 211 тестов × 8, 196 записей; build-only/SCA и побайтовая сборка отдельно |
| TDK-BUILD-01 | P2 | REVIEW: повторяемая сборка | Изолированный builder с 3 hash pins, devkit/SDK дважды, Python 3.11 Windows/Linux; приёмка ожидается |
| TDK-CLOSE-01 | P2 | BLOCKED: локальная очистка | Локальный Git, worktrees, процессы и измерения до/после; удалять только доказанно ненужное |

Не переходите на новую цель без фиксации результата текущей. Не добавляйте торговые операции, UI или стратегию в общий read-only слой. Метрики и evidence сохраняйте в отчётах; не копируйте историю в AGENTS.md.
