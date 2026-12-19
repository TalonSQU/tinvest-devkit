# Дорожная карта

[Русский — оригинал](ROADMAP.md) | [English](ROADMAP.en.md)

Главная цель — переиспользуемый инструментарий разработчика для собственных приложений, платформ, интеграций, аналитики и автоматизации на базе Т-Инвестиций. Торговый терминал — один из потребителей, а не сам продукт. Приоритет — независимые модули, стабильные публичные контракты и примеры интеграции. Offline исполнение и opt-in sandbox реализованы; production исполнение исключено.

Состояние на 19.12.2026. Универсальный инструментарий; существующий клиент read-only. [План платформы](TERMINAL_PLATFORM.md). Опубликованный релиз 0.2.0; разработка 0.2.16. [Доказательства релиза](RELEASE_0_2_0.md).

| ID | Приоритет | Задача | Критерий |
|---|---|---|---|
| TDK-CI-01 | P1 | DONE: согласованный CodeQL | PR #13 и main CI/CodeQL PASS; следующие сгруппированные обновления ещё не наблюдались |
| TDK-DOC-01 | P1 | DONE: двуязычная документация | PR #15, 83 теста на каждой платформе, 28 документов в sdist, CI/CodeQL PASS на main |
| TDK-SEC-01 | P1 | DONE: защита диагностических данных | PR #16, 93 теста на каждой платформе, CI/CodeQL PASS на main |
| TDK-SDK-PRIV-01 | P1 | PARTIAL: политика логов и телеметрии SDK | PR #28 и main PASS; Linux namespace/strace: 30 тестов, 21 loopback, 0 внешних назначений; Windows WFP #37 candidate PASS: 30 тестов, 42 loopback, 0 non-loopback, контроль 1 blocked; main PASS; PR #55 принят, main 0.1.34 5/5 PASS; TLS-сценарии 34/34 в независимом аудите обеих ОС; PR #56 принят после полного rerun Build reproducibility; native IPv6 loopback PASS, Winsock 10051, IPv6 WFP UNREACHABLE_NOT_VERIFIED; Windows владельца/live отдельно |
| TDK-SDK-01 | P1 | BLOCKED: проверка обновления SDK | Issue #20 закрыт как NOT_PLANNED, не как исправленный; TLS PEM/версия расходятся, Pillow SCA FAIL; обращение владельца зарегистрировано 14.12.2026; 17.12 ответ поддержки получен, обещаны исправления сертификатов/Poetry и изучение зависимостей; исправленный артефакт не получен (#76); pin 1.49.3 неизменён; 1.51.0 GitHub source кандидат REVIEW; #74 принят, 6/6 PASS, оба ОС: 340 blobs MATCH, 128/129 RECORD, 124/125 source/wheel MATCH (PEM отличается), Python constraints MISMATCH; source-build/runtime/SCA отдельно |
| TDK-SDK-PROBE | P1 | PARTIAL: доказательства wheel | PR #32 принят; пользовательский Schannel probe подтвердил 326841 байт и SHA-256 5264432718d17b87cb414f164d5c5e33c26cfd024d260e32042aebb465789179; CI TLS остаётся BLOCKED; полный RECORD и независимая проверка приложенных байтов PASS; 130 файлов, 129 хешей; source-build отдельно |
| TDK-SDK-PROVENANCE | P1 | BLOCKED: происхождение SDK | #36 detector принят, локальный exit 2 SOURCE_CONTENT_MISMATCH; требуется upstream объяснение и аттестация |
| TDK-SDK-PLAN | P1 | BLOCKED: безопасность зависимостей | #35 закрыт без merge, evidence в #20, Pillow 12.3.0, fix 13.0.0 вне ограничений SDK |
| TDK-SCA-LOCK | P2 | DONE: фиксация SCA toolchain | #38 принят, main 0.1.22 5/5 PASS; SCA SDK/devkit PARTIAL |
| TDK-SDK-METADATA | P1 | DONE: сравнение dependency contract | #39 принят, main 0.1.23 5/5 PASS, exact archive run exit 2, 20 contexts |
| TDK-POETRY-REPRO | P1 | DONE: механизм optional drift | #40 принят; main 0.1.24 PASS, Windows/Linux 2/2 reproduced; не аттестация издателя |
| TDK-RPC-01 | P1 | REVIEW: дедлайны и сбои | Дедлайн unary RPC, отключены gRPC retries; loopback-тесты; PR #49 принят: 0.1.28, 389 тестов на каждой из двух CI платформ, main 5/5 PASS; валидация и тесты исчерпания retry; реальные RPC-метрики отдельно |
| TDK-ACCT-01 | P1 | BLOCKED: реальная приёмка нескольких счетов | Разрешённый read-only токен и сверка ответов |
| TDK-BOOT-01 | P2 | DONE: надёжность bootstrap | PR #23; 140 тестов на платформу, свежий bootstrap и main CI/CodeQL PASS |
| TDK-BOOT-03 | P1 | DONE: защита существующих целей bootstrap | #158 принят; кандидат 7f9d3d3, 5/5 workflow PASS; CI 50489693937 свежий bootstrap Windows/Linux PASS; локальная приёмка отдельно |
| TDK-PERF-01 | P2 | DONE: поиск инструмента | PR #18, main CI/CodeQL PASS; 99 тестов на платформу; изолированный микробенчмарк в отчёте |
| TDK-INSTR-01 | P1 | DONE: фактический контракт InstrumentShort | PR #21; 115 тестов на платформу, CodeQL PASS, полная карточка только для единственного UID |
| TDK-PERF-02 | P2 | PARTIAL: измерения RPC | PR #25, 159 тестов; loopback P50/P95/P99, CPU и throughput подтверждены; #43 concurrent-client loopback benchmark PASS; измеряемый peak handlers 1; PR #50 принят, 0.1.29 main 5/5 PASS; измерение process residency Windows/Linux подтверждено; PR #53 принят, main 0.1.32 5/5 PASS; ограниченный endurance (16008 RPC с прогревом на двух ОС), частная память и дескрипторы; PR #54 принят, main 0.1.33 5/5 PASS; четыре синтетических TLS-контроля на Windows/Linux; main 0.1.36 (63bb93c), 5/5 workflow PASS: TLS RPC performance с двумя пулами subchannels; длительный soak, handshake/live, непрерывный peak и отсутствие утечек отдельно |
| TDK-SESSION-01 | P2 | DONE: явная read-only сессия | PR #26; 165 тестов на каждой из четырёх комбинаций; benchmark и lifecycle PASS |
| TDK-STACK-01 | P2 | PARTIAL: стек и SCA | PR #29/main PASS, 188 тестов × 8, 24/26 Linux и 25/27 Windows без известных находок; PR #52 принят, main 0.1.31 5/5 PASS; OSV commit query по двум исходным пакетам: положительный контроль PASS, находок нет, покрытие базы не доказано |
| TDK-LOCK-01 | P2 | DONE: фиксированные CI версии | PR #30/main PASS, 202 теста × 8, полный целевой инвентарь и ledger; сборка отдельно |
| TDK-HASH-01 | P2 | DONE: заранее закреплённые SHA-256 целевых wheel | PR #31 PASS, 211 тестов × 8, 196 записей; build-only/SCA и побайтовая сборка отдельно |
| TDK-BUILD-01 | P2 | PARTIAL: повторяемая сборка | PR #33/main PASS; два идентичных wheel для каждого пакета на каждой ОС, межплатформенные хеши различаются; PR #51 принят, main 0.1.30 5/5 PASS; сверка отчётов двух runners на ОС подтверждена; PR #56/57 выявили drift образов Windows при совпадающих wheel; main 0.1.36: третья Windows-реплика, обязательная пара одинаковых сред и равенство всех wheel, workflow 49613981385: 6/6 jobs PASS; 0.1.59 main run 49991882885: Linux image drift при совпадающих wheel; main 0.1.60 (ba433bc), 5/5 workflow PASS: третья Linux-реплика с тем же строгим gate; независимая организация и аттестация отдельно; #41 принят, main 0.1.25 PASS; #42 принят, main 0.1.26 PASS |
| TDK-BRANCH-01 | P1 | DONE: remote branch hygiene | #43 принят; удаление 36 heads подтверждено владельцем, REST: только protected main, 0 PR/issues, auto-delete=true; main 0.1.27 5/5 PASS; локальные worktree отдельно |
| TDK-CLOSE-01 | P2 | DONE: локальная очистка Git/worktree | 15.12.2026: owner log подтверждает clean main 0.1.31, 0/0, проверку обоих bundle, резервирование всех трёх audit worktree и удаление 3/3 без force; остаётся только основной worktree; экономия диска не измерена |
| TDK-ROOT-01 | P2 | DONE: контроль корня | PR #58 принят: 525 тестов на каждой ОС, 8/8 фаз PASS, 5/5 workflow кандидата; локальная инвентаризация отдельно |
| TDK-ROOT-02 | P2 | DONE: изоляция производителей | PR #59 принят, main 59f914e 5/5 workflow PASS; 534 теста на ОС, 8/8 фаз кандидата |
| TDK-TERM-01 | P1 | DONE: стакан и торговый статус | PR #60 принят, 548 тестов на каждой ОС, 5/5 workflow кандидата, Linux egress 48/48; live отдельно |
| TDK-TERM-02 | P1 | PARTIAL: справочники | PR #61/#65/#67–71 приняты; main 7208101 5/5 PASS, 643 теста/ОС: каталог, календарь и маржа, offline-оценка, купоны/дивиденды/события, карточки акций/ETF/фьючерсов/опционов/нот/ЦФА, индикативы. main 0.1.57 (05f455a), 5/5 workflow PASS: GetAssetBy для клиринговых сертификатов с проверкой наличия номинала; остаток полей и live отдельно |
| TDK-TERM-03 | P1 | PARTIAL: рыночная история | PR #63, main b22b43c 5/5 PASS; PR #64 принят, 596 тестов/ОС, 5/5 кандидата; GetLastTrades, GetClosePrices, offline CSV; 0.1.59 offline ZIP; main 0.1.60 (ba433bc), 5/5 workflow PASS: GetHistory для годовых свечей; дневные сделки и SQLite реализованы; полнота отдельно |
| TDK-TERM-04 | P1 | PARTIAL: аудит счёта | PARTIAL: долговременные наблюдения заявок и стопов, типизированное восстановление и контроль метаданных (#108, #121, #124, #126); live и полнота не подтверждены. |

Статическая проверка кандидата: `python -m tools.audit_sdk_wheel <wheel> --version 1.55.1 --sha256 <digest>` — проверяет внешний pin и RECORD без извлечения/импорта; не является аттестацией происхождения или одобрением безопасности. Реальный wheel и исходники проверены точными инструментами в локальной приёмке владельца. Сравнение: `python -m tools.compare_sdk_source` (см. --help); не аттестация сборки.

Не переходите на новую цель без фиксации результата текущей. Не добавляйте торговые операции, UI или стратегию в общий read-only слой. Метрики и evidence сохраняйте в отчётах; не копируйте историю в AGENTS.md.
