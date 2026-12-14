# Дневной отчёт — 14 декабря 2026 года

[Русский — оригинал](DAILY_REPORT_2026-12-14.md) | [English](DAILY_REPORT_2026-12-14.en.md)

Проект: tinvest-devkit, версия 0.1.1. Границы дня: UTC+03:00. Охвачена доступная сессия GitHub; локальные сессии Windows недоступны. Исходный main: 61ceddfcadca58aa9cd246694efac42b4b000ee7. Снимок после инфраструктурной интеграции: dba3db27abb5983edfce63bb0a081de417a48d15. Документальный коммит после снимка не меняет версию.

## D01. Итог дня
P1 — PARTIAL: удалённый аудит выполнен в доступной области. P2/P3 — COMPLETE для TDK-CI-01: CodeQL синхронизирован, проверки на PR и main прошли, конфликтующие обновления закрыты. P4 — PARTIAL: удаление веток и локальная очистка недоступны. Полная готовность продукта для реальных брокерских сценариев не заявлена.

## D02. Хронология
Проверены main, манифесты, клиент, mapper, config, doctor, документы и CI. По логам 30.11.2026 установлена причина отказов #11 и #12. Созданы edc21c3 (Update CodeQL actions together) и feac67b (Group CodeQL dependency updates). PR #13 создан 14.12.2026 05:46:30 UTC, проверки завершились success, PR объединён с main. После проверок итогового main закрыты #11 и #12 как заменённые #13, добавлены пояснения.

## D03. План и критерии
| Шаг | Результат | Статус |
|---|---|---|
| CI-01 | Диагноз двух отказов | DONE |
| CI-02 | Одинаковый SHA обоих CodeQL actions | DONE |
| CI-03 | Группировка Dependabot | DONE |
| CI-04 | Diff, авторство, CI, CodeQL | DONE |
| CI-05 | Merge #13, main PASS, #11/12 закрыты | DONE |
| CLOSE-01 | Инвентаризация remote | DONE |
| CLOSE-02 | Ветки и локальные артефакты | BLOCKED |
| CLOSE-03 | Отчёт и снимок | REVIEW до документальной интеграции |

## D04. Функциональность
Read-only фасад официального SDK, независимые модели, Decimal, конфигурация, doctor, scaffold, bootstrap. Код подтверждает account scope, поиск UID, отказ от неоднозначного тикера, конечную cursor-пагинацию и retry UNAVAILABLE. Изменён только процесс CI, новых функций и торговых операций нет.

## D05. Архитектура
Сохранено разделение config/client/mapper/models/doctor/scaffold/bootstrap. Лимит 100 страниц × 1000 операций = теоретически до 100 000 элементов при соблюдении сервером лимита. Повтор cursor завершает запрос ошибкой. Retry — 3 попытки, задержки 0.5 + 1.0 = 1.5 с без времени RPC. Переписывание архитектуры не обосновано.

## D06. Исследование
Логи #11 (46511441468) и #12 (46511456003) показали ошибку смешения версий 4.39.1/4.39.5. Повторный запуск отвергнут: не устраняет причину. Использована [документация Dependabot](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference): groups/patterns. [Changelog CodeQL](https://github.com/github/codeql-action/blob/main/CHANGELOG.md) и точный тег v4.39.6 подтвердили выпуск от 09.12.2026, SHA 819595899d1cfe1cc8699600736abce75d59edb3. Эта версия новее исходно предложенной 4.39.5. [Upstream SDK](https://github.com/Invest-SDK/invest-python) содержит артефакт 1.51.0; совместимость не подтверждена, поэтому SDK сохранён. Источники для следующей цели: [SDK](https://developer.tbank.ru/invest/release/new_sdk_repo), [deadlines](https://developer.tbank.ru/invest/intro/developer/deadlines), [лимиты](https://developer.tbank.ru/invest/intro/intro/limits).

## D07. Тесты
| Снимок | CI | CodeQL |
|---|---|---|
| main 61ceddf | 41541475722 success | 41541475789 success |
| PR #11 | 46511441359 success | 46511441468 failure |
| PR #12 | 46511455697 success | 46511456003 failure |
| PR #13 feac67b | 49221956389 success | 49221956325 success |
| main dba3db2 | 49222132456 success | 49222132574 success |

На #13 Windows и Linux: по 79 passed, 16 warnings; compileall, pip check, build wheel, inspect wheel PASS. Jobs 151425388486 и 151425389031. Main после merge — обе проверки success. Real broker, sandbox, нагрузка/soak, текущий bootstrap NOT_RUN. Исторический RELEASE_0_1_1 не заменяет свежую реальную приёмку. TLS и обязательные проверки не отключены.

## D08. Метрики
| Метрика | До | После | Δ |
|---|---:|---:|---:|
| Windows pytest, с | 1.59 | 1.00 | -37.1% |
| Linux pytest, с | 0.78 | 0.46 | -41.0% |
| Windows интервал job log, с | 55.30 | 53.74 | -2.8% |
| Linux интервал job log, с | 21.46 | 15.65 | -27.1% |
| Тесты на платформу | 79 | 79 | 0 |
| Предупреждения | 16 | 16 | 0 |
| Файлы wheel | 15 | 15 | 0 |

Формула (после − до) / до × 100%. Интервалы — timestamp первой и последней строки job. Исходные jobs 125606445421 и 125606445722, последующие указаны в D07. По одному запуску, разные runner и транзитивные зависимости; доказанного ускорения продукта нет. CPU/GPU/RAM/VRAM, P95/P99, throughput, реальные RPC и размер wheel в байтах NOT_RUN. Статическая находка: resolve_instrument выполняет вложенный перебор matches для каждого UID, O(u×n), worst-case O(n²); однопроходная проверка потенциально O(n), требует benchmark и тестов.

## D09. Диагностика
Doctor имеет checks name/status/detail, но не полноценные корреляционные ID и метрики latency. str(error) и Settings repr с token создают потенциальный риск раскрытия, не доказанный инцидент. Нужны отрицательные тесты с фиктивными секретами. CI-логи доказали первопричину сбоя.

## D10. Стек
| Компонент | До → после | Примечание |
|---|---|---|
| Python | 3.11 → 3.11 | CI Windows/Linux |
| t-tech-investments | 1.49.3 → 1.49.3 | pinned commit + SHA-256 |
| pytest | 9.2.0 → 9.2.0 | dev |
| grpcio | 1.85.1 → 1.86.0 | CI dependency resolution |
| grpcio-tools | 1.81.1 → 1.81.2 | транзитивно |
| protobuf | 6.33.6 → 6.33.6 | CI |
| sentry-sdk | 2.73.0 → 2.78.0 | транзитивно |
| certifi | 2026.10.23 → 2026.11.20 | транзитивно |
| setuptools | >=77 | Windows CI 84.2.1 |
| checkout / setup-python | 7.0.1 / 7.1.0 | pinned SHA |
| CodeQL | 4.39.1 → 4.39.6 | оба шага, PASS |
| Dependabot | weekly → weekly + group | конфигурация |

Транзитивные версии взяты из логов, не ручные обновления. Полный EOL/CVE-инвентарь не выполнен. SDK registry указан upstream; прежняя TLS-проблема требует безопасной проверки до смены канала.

## D11. Окружение
Локальные Windows, PATH, диски, службы, другие проекты и общие кеши недоступны. git ls-remote в облачной среде не разрешил DNS, использован GitHub connector. Установок на ПК не проводилось.

## D12. Безопасность
Read-only контракт сохранён, секреты не запрашивались. SDK и Actions закреплены, permissions ограничены конфигурацией. CodeQL success не доказывает отсутствие всех уязвимостей. SCA/secret scan и реальные права токена NOT_RUN.

## D13. Дизайн
Библиотека и CLI, не графический продукт. GUI/Philips, презентация, dark/light не применимы к CI-цели. Реальный CLI UX отдельно не проверялся.

## D14. Git/версии
Версия 0.1.1 сохранена. Коммиты edc21c3 и feac67b — автор и коммитер TalonSQU; merge dba3db2 — автор TalonSQU, коммитер web-flow. Сообщения перечитаны и сопоставлены с diff. Исторический Merge pull request #4 / chore(deps-dev) менее естественен, историю не переписывали. Новых релизов/тегов нет. Историческая политика Protect main указана в RELEASE_0_1_1; свежая отдельная выгрузка ruleset недоступна, merge выполнен без bypass.

## D15. Чистота
До: 0 открытых issues, 2 PR, 8 remote-веток с main. После инфраструктурного merge: 0 issues, 0 PR, 9 remote-веток, включая рабочую. Следующая страница branches пустая. GitHub size 165 KiB до/после — метаданные, не физический диск.
Ветки с 0 уникальных коммитов относительно исходного main: codex/release-0-1-1-docs (0 ahead/9 behind), codex/release-0.1.1-docs (0/11), codex/tinvest-devkit-0.1.1 (0/13), dependabot/github_actions/actions/checkout-7.0.1 (0/7), dependabot/github_actions/actions/setup-python-7.1.0 (0/4). Ветки #11/#12 содержали по одной замене версии, функционально заменены #13. codex/codeql-version-sync — рабочая до документальной приёмки. main KEEP. Остальные REVIEW до проверки актуальных refs, protection, локальных worktrees, процессов и пользовательских изменений. Connector не предоставляет delete-ref.

## D16. Навыки
Прочитаны Project Audit, Repository Workflow, Project Cleanup из TESSERA v0.1.1. Применены процедуры сопоставления источников, exact SHA, CI и классификации веток. Локальные скрипты не запускались; установки и автоактивации не было.

## D17. Очистка
Два устаревших PR закрыты, один новый принят и закрыт. Ветки классифицированы, не удалены. Локальные размеры и физическое освобождение неизвестны. Без destructive reset/clean/prune/force push. История, исходники и evidence сохранены.

## D18. Ресурсы
Не запускались GUI, локальные процессы, контейнеры, тестовые серверы или брокерские операции. GitHub CI закончился; не отменялись чужие jobs. Пользовательские процессы и монитор не затронуты.

## D19. Backlog
| Приоритет | Находка | Следующее действие |
|---|---|---|
| P1 | SDK 1.49.3 vs 1.51.0 | Exact SDK diff, изолированный regression, bootstrap, real read-only smoke |
| P1 | Settings token repr и doctor str(error) | Отрицательные тесты, sanitization |
| P1 | Нет явно enforced RPC deadline | Проверить SDK/interceptor, bounded timeout, failure tests |
| P1 | Реальная приёмка нескольких аккаунтов отсутствует | Read-only token, точный account ID, проверка ответа |
| P2 | O(n²) worst-case resolve_instrument | One-pass вариант и benchmark |
| P2 | Новый SDK client на каждом вызове | Замер cold/warm latency, channel reuse, lifecycle и лимиты |
| P2 | Нет runtime latency/throughput/SCA baseline | Воспроизводимые метрики |
| P2 | Старый owner Sashido01, DEVELOPMENT 61 vs 79 tests | Согласовать документацию |
| P2 | AGENTS.md и CHECKPOINT.md по проверенным путям не найдены | Инвентаризировать действующие документы |
| P3 | CI только 3.11 при requires-python >=3.11 | Проверка актуальных Python и SDK |

Не реализовано, чтобы не расширять активную CI-цель.

## D20. Блокеры
Локальная среда/данные/другие сессии недоступны; удаление refs через connector отсутствует. Один вызов merge отклонён валидатором из-за имени параметра; исправлен, состояние до корректного запроса не изменилось.

## D21. Эффективность AI
Одна активная линия, одна принятая инфраструктурная задача, два коммита, один продуктовый PR, два устаревших PR закрыты. Повторных CI запусков без причины не было. AI-токены, лимит Codex и время активного вычисления неизвестны. Переиспользованы Actions и Dependabot.

## D22. Готовность
TDK-CI-01 COMPLETE: одинаковые SHA, группа обновлений, точный PR PASS, merge, main PASS, старые PR закрыты. Фактическое создание следующего группового PR ещё не наблюдалось. P1/P4 PARTIAL. Готовность всего продукта не выражена произвольным процентом.

## D23. Следующая сессия / checkpoint
Проект TalonSQU/tinvest-devkit, версия 0.1.1, инфраструктурный HEAD dba3db2; документальный HEAD проверить отдельно. TDK-CI-01 завершена, новая цель не активирована. Ближайшее действие: завершить CLOSE — сверить локальный Git/remote, worktrees, процессы, измерить до/после безопасной очистки, удалить только принятые и неиспользуемые refs. После отдельного старта следующая рекомендуемая цель: проверить совместимость официального SDK и безопасность read-only контракта, начиная с baseline и exact SDK diff.

## D24. Ограничения
Не весь исходный код прочитан. Нет локального доступа, полного dependency/CVE audit, E2E и физического размера. Документ фиксирует снимок до собственного документального коммита; итоговая интеграция проверяется отдельно без цикла обновления HEAD.

## Карта охвата R01–R35
| R | Оценка | Обоснование |
|---|---|---|
| 01–02 | PARTIAL | Продукт/границы/цель определены, локальные факты недоступны |
| 03–04 | PARTIAL | README/docs прочитаны, AGENTS/CHECKPOINT по корневым путям не найдены |
| 05–06 | PASS для CI-цели | Цель и последовательность зафиксированы |
| 07–08 | PASS в доступной области | Детерминированная сверка, три процедуры TESSERA применены вручную |
| 09 | NOT_APPLICABLE | Существующий проект |
| 10 | PARTIAL | Архитектура и отдельные исходники |
| 11–13 | PARTIAL | Манифесты, CI версии, upstream; нет полного локального аудита |
| 14–16 | PARTIAL | Read-only, CodeQL, doctor; не все проверки выполнены |
| 17–20 | PARTIAL | CI метрики, runtime baseline отсутствует |
| 21–22 | PASS для сбоя | Официальные источники, два лога, устранена причина |
| 23 | PARTIAL | Одна линия, AI usage недоступен |
| 24–27 | PARTIAL | Remote SHA/авторство/CI/PR проверены, локальный Git и удаление веток недоступны |
| 28 | PARTIAL | Документация и backlog в доступной области |
| 29–31 | NOT_APPLICABLE к CI | Не GUI-задача |
| 32–33 | PARTIAL | CI завершён, remote-инвентаризация, нет локальной очистки |
| 34 | PASS для отчёта | Факты, ограничения и метрики |
| 35 | PARTIAL | Четыре регламента прочитаны, глобальные инструкции не изменялись |

Статусы относятся к проверенной области, не к сертификации продукта.

## Дополнение: двуязычная документация и безопасная диагностика

- Исходное дерево `38f21e128d8602494d9729104b2720d0fe8e6d17`: получены 41/41 файла, 11 Markdown, 221259 логических байт. Исторический снимок выше сохранён.
- TDK-DOC-01 DONE: PR #15, merge `0f26d57429aba03f7a848499c587b3452d8bd944`; 14 пар Markdown, русский основной, английские `.en.md`, двуязычные шаблоны, проверки пар/ссылок/команд, включение документации в sdist. CI PR [49226469199](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49226469199): Windows 83 passed (0,85 с), Linux 83 passed (0,71 с), 16 предупреждений SDK на платформу, wheel 15 файлов, sdist 28 документов; CodeQL [49226469215](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49226469215) PASS. Main CI 49226639909 и CodeQL 49226639872 PASS.
- TDK-SEC-01 DONE: PR #16, merge `0f504fb89d65b515349e31aa7dc33a29fa88b624`; исключены токен и account ID из repr/str Settings, безопасные ошибки doctor, временный фильтр SDK-логгера в CLI, десять новых тестов на синтетических данных. CI PR [49227253311](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227253311): Windows 93 passed (0,65 с), Linux 93 passed (0,78 с), 16 предупреждений на платформу, wheel 15 файлов, sdist 28 документов; CodeQL [49227253387](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227253387) PASS. Main CI [49227515478](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227515478) и CodeQL [49227515515](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49227515515) PASS.
- TDK-SDK-PRIV-01 IN_PROGRESS: статическое сравнение upstream `5b3bcca6af9d3a4e0bc347261ee6f6493acfe814` (1.49.3) и `79c1eec76a691c15b55e825a8e4d1a94abe75f67` (1.51.0). Blob SHA файлов `t_tech/invest/_error_hub.py`, `_errors.py`, `clients.py` совпадают. Инициализация Sentry, обработка RPC и stream-исключений не изменились в этих файлах. Обновление SDK само по себе не подтверждает устранение риска. Следующий шаг — тест с синтетическими данными и контролируемым транспортом без реального токена и внешней отправки; определить допустимую политику логирования/телеметрии. Фактическая утечка не установлена.
- Версия 0.1.3 — кандидат, опубликованный релиз остаётся 0.1.1. Дерево после PR #16: 60 файлов, 305995 логических байт, 28 Markdown. Это сумма размеров blobs, не размер диска. Времена pytest — отдельные наблюдения CI, не контролируемый benchmark. Локальная очистка, реальный брокерский E2E и полный CVE-аудит не выполнены. Документальное дополнение не изменяет версию продукта.

## Дополнение: 0.1.4 и транспортная ревизия

TDK-PERF-01 DONE: PR #18, merge f79ad9bced8f6bae1af3215017eb02b6c469eaeb. CI PR [49235361816](https://github.com/TalonSQU/tinvest-devkit/actions/runs/49235361816) Windows 99 passed/16 warnings (0,93 с), Linux 99 passed/16 warnings (0,51 с); CodeQL 49235361786 PASS. Main CI 49235558663 и CodeQL 49235558692 PASS. 6 новых тестов; 121 последовательность синтетических совпадений проверена против baseline. Однопроходная индексация O(n) в среднем; сортировка O(u log u) при неоднозначности. Микробенчмарк воспроизведённого ядра (Python 3.13.5 Linux x86_64, упрощённый dataclass, уже подготовленные уникальные UID, медиана 7 серий по 3 запуска, включая сортировку, без SDK и сети): 100 — 0,1970/0,0124 мс, 1000 — 20,2999/0,1286 мс, 5000 — 455,5175/0,7338 мс (старый/новый). Не метрика всего приложения.

TDK-SDK-PRIV-01 и TDK-RPC-01: статически сверены прежние и альтернативные unary-сервисы 1.49.3. Альтернативный клиент использует request-объекты; прямой переход несовместим. В кандидате 0.1.5 выбран меньший шаг: переиспользовать прежние SDK unary-сервисы и TLS-канал без глобальной настройки error hub, добавить deadline interceptor. Принято проектное значение 10 с на попытку, не SLA и не общий дедлайн пагинации; gRPC retries отключены, прикладные повторы UNAVAILABLE сохранены. Подготовлены loopback-тесты синтетических запросов и отказов, CI ещё требуется. Нет реального токена и внешней приёмки. Источники: [T-Bank deadlines](https://developer.tbank.ru/invest/intro/developer/deadlines), [gRPC deadlines](https://grpc.io/docs/guides/deadlines/), [gRPC retry](https://grpc.io/docs/guides/retry/).

## Дополнение: 0.1.6–0.1.7

PR #19 main CI 49236214412 и CodeQL 49236214505 PASS. 0.1.6 TDK-INSTR-01: PR #21, merge a443260c73970121f8ede4a3de6129d922fb131f. Проверены protobuf InstrumentShort в 1.49.3 и 1.51.0: currency/min_price_increment отсутствуют. Уникальный UID требует одного GetInstrumentBy в том же канале; неоднозначность возвращает InstrumentCandidate. 115 passed/51 warnings на платформу (Linux 2,03 с; Windows 2,55 с), CI PR 49238420289, CodeQL 49238420306 PASS, wheel 16 файлов, sdist 28 документов. Не заявляется ускорение реальных RPC: для уникального UID теперь два чтения вместо одного ошибочного. В 0.1.7 подготовлены request-object адаптеры на прежнем SDK 1.49.3 и непустые protobuf fixtures; проверка CI требуется. Прямой переход на 1.51.0 не выполнен: требуется подтверждение происхождения и хеша нового архива, тестирование и разрешённый live read-only smoke. Upstream GitHub README содержит явное заявление о независимой разработке, поэтому сам по себе не доказывает официальный статус.

Уточнение источника SDK: [канал T_InvestAPI](https://www.tbank.ru/invest/social/profile/T_InvestAPI/) 12 октября сообщил о временном переносе SDK на GitHub и указал wheel 1.51.0. Это подтверждает объявленный канал, но не контрольную сумму конкретных байтов. В [списке тегов GitLab Т-Банка](https://opensource.tbank.ru/invest/invest-python/-/tags), проверенном 14.12.2026, 1.55.1 (1943d588) новее 1.55.0 (bd428ef8, отмечен Release); доступны сведения о 1.51.1 (180bdc67) и 1.51.0 (5b12913b). Наличие тега 1.55.1 не доказывает наличие опубликованного wheel. Следующая проверка — выбрать новейший проверяемый официальный дистрибутив и точный SHA-256; не устанавливать неподтверждённый архив и не отключать TLS.

PR #22 первая проверка CI 49238930236: Linux 117 passed/24 warnings, Windows 116 passed/1 failed/24 warnings; CodeQL 49238930270 PASS. Единственная ошибка — допуск серверного time_remaining в retry-тесте, исходные значения не были выведены. gRPC Core v1.86.0 [timeout encoding](https://github.com/grpc/grpc/blob/v1.86.0/src/core/lib/transport/timeout_encoding.cc) округляет длительности вверх. Гипотеза округления/тайминга не доказана для конкретного падения. Тест теперь измеряет точные client-side дедлайны на каждом RPC и сохраняет ограниченную серверную проверку с выводом значений; отдельный тест фактического DEADLINE_EXCEEDED не изменён. Продуктовый дедлайн не увеличен. Повторная проверка требуется.

## Дополнение: применение TESSERA и 0.1.8

0.1.7: PR #22 повторный CI 49239309138 / CodeQL 49239309031 PASS; Windows 117 passed, 24 warnings, 4,20 с; Linux 117 passed, 24 warnings, 3,42 с; merge fbcdfb8abc0f33fe0a5eec105675a5931c4611c1. Main CI 49240433929 и CodeQL 49240434049 PASS. Опубликованный релиз остаётся 0.1.1.

Применён TESSERA v0.1.1: immutable Release, аннотированный тег f06869af2e80f40a7ed1688096b362e3cb0af3b1 → commit 99128263d2b3d1202be6be5b4a93c49d02ea23ca. ZIP и аттестация не перепроверялись; проверены точные исходники двух read-only helpers через Git blob SHA и исполнены в изолированном каталоге Linux/Python 3.13.5. plan_tasks.py blob 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39: exit 0, READY_WORK, selection TDK-BOOT-01 START; waiting TDK-ACCT-01, TDK-CLOSE-01, TDK-MAIN-017, TDK-SDK-01 на момент снимка. SHA256 временного JSON-снимка dbd26a056d02711ebde85722907ea658583ad40d76b8d7ca1d37ff952f63bc57. next_version.py blob 193dad05b6d78170bbd98eea65497e01d213eedc: 0.1.7 --mode work → 0.1.8, exit 0. Repository Workflow/GitHub Agent, Project Audit и Project Cleanup применены вручную через connector; локальные git_inspector/github_preflight/cleanup не запускались: нет пользовательского checkout. План — рекомендация, не атомарная блокировка и не разрешение записи.

TDK-SDK-01: [документация Т-Банка](https://developer.tbank.ru/invest/release/new_sdk_repo) подтверждает официальный индекс, [теги](https://opensource.tbank.ru/invest/invest-python/-/tags) — 1.55.1 и 1.55.0; индекс и страницы пакетов не доступны для проверки байтов в текущей среде. Не обновлял SDK. TDK-BOOT-01: устранено расхождение pytest и добавлена валидация имён согласно Python identifiers/keywords, Windows device names и правилам распределений. Добавлен реальный bootstrap smoke на обеих CI-платформах, без брокера и секретов; приёмка ещё требуется. Дополнительное время свежего bootstrap измеряется в CI, не выдаётся за ускорение. Не менялись production, опубликованные теги или данные пользователя.

## Дополнение: 0.1.9 / TDK-STACK-01

0.1.8 main 691111b3020e692a3926b1cf8f14b73ae965d3a0: CI 49241613705 и CodeQL 49241613639 PASS. Linux 140 passed/24 warnings (3,49 с), bootstrap 14,205 с; Windows 140 passed/24 warnings (4,17 с), bootstrap 32,516 с. Фактически установлены SDK 1.49.3, grpcio 1.86.0, grpcio-tools 1.81.2, protobuf 6.33.6, sentry-sdk 2.78.0, urllib3 2.8.0, certifi 2026.11.20, pytest 9.2.0. Это журнал CI, не lockfile и не результат SCA. TESSERA v0.1.1: повторно проверены blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и 193dad05b6d78170bbd98eea65497e01d213eedc. plan_tasks.py exit 0 READY_WORK → TDK-STACK-01 START, снимок SHA256 670eedd17d6e76ed05772359b3b6480e9557be66c210520959a59aa31e90a395; SDK заблокирован, PERF-02 отложен по приоритету, не искусственная техническая зависимость. next_version.py 0.1.8 --mode work → 0.1.9. Проверка точного снимка и методика Project Audit применены через GitHub connector. Новая CI-матрица и SCA в отдельном Stack workflow: Python 3.11 Linux и 3.14 Linux/Windows; scanner 2.10.1 опубликован 10.06.2026, PyPI показывает provenance и SHA256 wheel 99ef3f600a317c1945f1e89e227ef26e1c2d618429b8bd3fa6f4f7c440c4611a (сведения реестра, не локальная проверка wheel). Проверки ещё не завершены. Источники: [CPython](https://devguide.python.org/versions/), [pip-audit](https://pypi.org/project/pip-audit/2.10.1/), [исходники pip-audit](https://github.com/pypa/pip-audit/tree/8894eb8cee033531a1fbd9f2fb160892531c14e3). Не менялись минимальный Python, SDK, правила защиты или релиз.

## Дополнение: 0.1.9 приёмка и 0.1.10 стенд RPC

Первый Stack run 49243795519: 3.14 Windows/Linux 150 passed/24 warnings, SCA PARTIAL 25/27 и 24/26 без известных находок; на Linux 3.11 setuptools 79.0.1 — две уникальные advisories, три строки (одна дублировалась). PYSEC-2026-3447/CVE-2026-59890: [PyPA DB](https://github.com/pypa/advisory-database/blob/main/vulns/setuptools/PYSEC-2026-3447.yaml) и [NEWS v84.2.1](https://github.com/pypa/setuptools/blob/v84.2.1/NEWS.rst) подтверждают фикс 83.0.0, исходная GHSA ещё пишет Patched versions None. [GHSA-xmj3-9gf7-h52w](https://github.com/pypa/setuptools/security/advisories/GHSA-xmj3-9gf7-h52w) фикс 84.1.0; применимость к штатному PEP517/Linux не доказана. Повышена граница setuptools>=84.1.0 во всех штатных путях, дубли устранены только в представлении. Точный PR #24 head 3d2489e25f9fac51b2619cce3281b95836e4a6c0: CI 49244190810, CodeQL 49244190816, Stack 49244190904 PASS. 152 теста/24 warnings на каждой из четырёх комбинаций (Linux 3.11 3,69 с, Windows 3.11 4,92 с, Linux 3.14 3,33 с, Windows 3.14 3,54 с). Bootstrap 3.11 Linux 16,356 с, Windows 33,484 с; 10 команд, отдельный smoke PASS. SCA: 3.11 Linux 24/26; 3.14 Linux 24/26; 3.14 Windows 25/27, setuptools 84.2.1 везде, 0 известных находок в проверенных пакетах, 2 непроверенных SDK/devkit на окружение, статус PARTIAL. Не делаем вывод о чистоте SDK. Merge 138de9a9eba9b0926fe87e1dd1a515dc42bf29e0; main CI 49244557672, CodeQL 49244557609, Stack 49244557668 PASS.

TESSERA: plan_tasks.py exit 0 READY_WORK → TDK-PERF-02 START; снимок SHA256 373308fb4ddbc25a0513e9971ea8cd5e4fd76e0c9edbdce71dbd0e61ae3de2e6. next_version.py 0.1.9 → 0.1.10. Независимый предварительный контроль Python 3.13.5/grpcio 1.80.0 на generic bytes echo (не SDK/не TLS), 200 samples на режим, медиана 0,785/0,514 мс, P95 2,219/1,227 мс, P99 6,639/3,010 мс; отношение медиан 1,53. Это не измерение продукта и не обещание ускорения. Подготовлен реальный SDK loopback benchmark на закреплённом 1.49.3; результаты CI требуются. Политика канала штатного клиента не менялась. Системные ресурсы памяти/диска и реальный TLS отдельно. Issue #20 остаётся открыт.

## Дополнение: 0.1.10 приёмка и 0.1.11 сессия

PR #25 head 693ffebdb230480ac76f4918eb8e91be9a2eed7c: CI 49245073987, Stack 49245073796, CodeQL 49245073877 PASS. 159 тестов/24 предупреждения на каждой из четырёх комбинаций (Linux 3.11 3,41 с; Windows 3.11 4,21 с; Linux 3.14 3,32 с; Windows 3.14 4,22 с). Bootstrap 12,166/37,422 с Linux/Windows. SCA 24/26, 24/26, 25/27, без известных находок в проверенных пакетах, два source-only не проверены. Loopback SDK 1.49.3/grpc 1.86.0, 200 samples на режим, 402 RPC и 202 канала с прогревом, все закрыты. Linux per-call/reused: median 0,939975/0,613173 мс, P95 1,162237/0,745385, P99 1,28749/0,811362; sequential RPC/s 1046,655/1612,642; CPU 219,043345/144,100445 мс. Windows: median 0,9155/0,66565, P95 1,0529/0,7716, P99 1,1177/0,8433; RPC/s 1072,701/1471,528; CPU 171,875/171,875 мс. Отношения медиан 1,533 и 1,375; TLS/live не измерялись. Merge a5911514b986428d0d314e8f5f09cf647934e6d0; main CI 49246453417, Stack 49246453451, CodeQL 49246453455 PASS.

TESSERA v0.1.1: заново сверены Git blob SHA plan_tasks.py 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и next_version.py 193dad05b6d78170bbd98eea65497e01d213eedc. Запуск plan_tasks.py exit 0, READY_WORK → TDK-SESSION-01 START и TDK-PRIV-RESEARCH START, snapshot SHA256 71921bc09ff124a6c8eac3859bed220d9efe743fcd6e3e74bc2679e954d12c35. next_version.py 0.1.10 → 0.1.11. План рекомендательный, не lock. Выбрана явная последовательная сессия вместо изменения глобальной политики; добавлены проверки lifecycle/thread/token/reentrance/retry/deadline и custom factory. Стенд использует публичный session(). Приёмка ещё требуется. [gRPC performance](https://grpc.io/docs/guides/performance/) рекомендует reuse; [gRPC Python](https://grpc.github.io/grpc/python/grpc.html?highlight=call) описывает close и потокобезопасность канала, но это не гарантирует потокобезопасность SDK-сервисов; сессия ограничена одним потоком. Официальный [SDK index](https://developer.tbank.ru/invest/release/new_sdk_repo) подтверждён документацией; прямой индекс/метаданные пакетов недоступны для чтения в текущем web-инструменте. Нужна проверка wheel и независимого SHA-256 по официальному реестру, без установки непроверенного пакета. Issue #20 открыт. Локальный checkout и live broker недоступны; не менялись токены, production, теги и Rulesets.

## Дополнение: 0.1.11 приёмка и 0.1.12 проверка реестра

PR #26 head 00ee3a335c1249f96bfb82c83eda1966dc2ea07c: CI 49246993304, Stack 49246993357, CodeQL 49246993309 PASS. 165 тестов/24 предупреждения на четырёх комбинациях (Linux 3.11 4,57 с, Windows 3.11 5,40 с, Linux 3.14 4,80 с, Windows 3.14 5,56 с). Bootstrap 10,803/24,484 с Linux/Windows. SCA 24/26, 24/26, 25/27 без известных находок, два пакета не проверены. Публичный session() loopback: Linux median 0,604617/0,377474 мс, P95 0,710631/0,448426, P99 0,899296/0,829131, RPC/s 1585,393/2547,766, CPU 145,150738/94,636338 мс; Windows median 0,7089/0,49785, P95 0,8656/0,585, P99 0,9827/0,6839, RPC/s 1373,206/1988,726, CPU 171,875/140,625 мс. По 200 samples в каждом режиме, 402 RPC/202 канала с прогревом, все закрыты. Отношение медиан 1,602/1,424; разные runners не сравниваются как ускорение между версиями. Merge 6452d5aad504f6fd79e06bfb9ab572aab9904cff, main CI 49247288870, Stack 49247288729, CodeQL 49247288787 PASS.

TESSERA: повторно проверены blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK → TDK-SDK-PROBE START, snapshot SHA256 3dde5e1518aaa6c33ea460821955ff59fca4f1de25b971987e84bbd3862e8d8c; next_version.py 0.1.11 → 0.1.12. Официальный индекс по документации Т-Банка подтверждён, web-инструмент не смог прочитать прямой index/package API. GitLab по умолчанию может перенаправлять запрос отсутствующего пакета в PyPI даже с --index-url. Выбран строгий диагностический probe без установки, без внешнего fallback; отдельный CI для 1.55.1 и 1.55.0. Проверка байтов и METADATA ещё ожидается, source-build attestation отдельно. Источники [GitLab PyPI registry](https://docs.gitlab.com/user/packages/pypi_repository/), [GitLab PyPI API](https://docs.gitlab.com/api/packages/pypi/), [Python Packaging](https://packaging.python.org/en/latest/specifications/simple-repository-api/). Повторное чтение _errors.py, logging.py, _error_hub.py на 5b3bcca6af9d3a4e0bc347261ee6f6493acfe814 подтвердило raw details()/tracking ID в SDK-логгере; утечка реальных данных не установлена. Исследована независимая изоляция Linux network namespace и strace; не запускались, приёмка egress остаётся открытой. Issue #20 не закрыта. Не менялись SDK pin, production, tags или Rulesets; локальный checkout недоступен.

## Дополнение: 0.1.13, защита SDK и локальный блокер

0.1.12 merge 989326739cb75eeb9ed990388058c5cea06e99cc: PR #27 179 тестов на четырёх комбинациях, CI/Stack/CodeQL PASS; main CI 49248284971, Stack 49248284926, CodeQL 49248284946 PASS. Пользователь 14.12.2026 предоставил вывод локального PowerShell: 1.55.1 и 1.55.0 BLOCKED (URLError); тот же результат GitHub Actions 49247918521. Это пользовательское свидетельство, не независимый доступ к ПК; причина не установлена. SDK pin 1.49.3 сохранён. TESSERA v0.1.1: заново сверены Git blob SHA plan_tasks.py 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и next_version.py 193dad05b6d78170bbd98eea65497e01d213eedc; фактический запуск Linux/Python 3.13.5, READY_WORK → TDK-PRIV-01 и TDK-SDK-DIAG, SHA256 снимка f9abdda89bce40a1feeac12c9fa39153e4cf22d849968c771ad45fc2041dfb6e; next_version 0.1.13. Контекстное ограничение логов восьми методов и независимый Linux network namespace/strace с отрицательным контролем подготовлены; CI ещё требуется. Диагностика URLError.reason теперь типизирована и не выводит сырой текст. Локальный checkout и реальный API не проверялись. Полная приватность не доказана. Источники: [Python logging](https://docs.python.org/3.11/library/logging.html), [urllib.error](https://docs.python.org/3.11/library/urllib.error.html), [Linux network namespaces](https://man7.org/linux/man-pages/man7/network_namespaces.7.html), [strace](https://man7.org/linux/man-pages/man1/strace.1.html).

## Дополнение: 0.1.14 — матрица Python

0.1.13 main f100dcbf5aa081ac763584fce88187c16a375b8c: CI 49250845369, Stack 49250845289, CodeQL 49250845363 PASS. PR #28: 186 тестов/24 предупреждения на четырёх комбинациях, Linux изолированный egress 30 тестов PASS, 21 loopback, 0 non-loopback, контрольная попытка обнаружена и заблокирована. Пользователь предоставил повторный локальный SDK_PROBE 1.55.1: TLS_CERTIFICATE code=20, совпадает с GitHub Actions, связь с VPN не доказана. Запланирована отдельная ручная проверка временного host route IPv4 /32 без отключения VPN и TLS; Windows route не менялся в этой сессии. TESSERA v0.1.1: проверены blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK → TDK-STACK-02 START и TDK-SDK-DIAG START, snapshot SHA256 e089a6a00ea1c9919082426766dbe3aaa8d50d4f0a246963d5c649f2c5ce8273; next_version 0.1.14. Stack расширен до 8 комбинаций; добавлен канонический digest name/version для сопоставления инвентаря, не lockfile. Два теста fingerprint. Приёмка ожидается. SDK pin, минимальный Python и rulesets сохранены. Источники: [CPython](https://devguide.python.org/versions/), [pip repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/), [Microsoft New-NetRoute](https://learn.microsoft.com/en-us/powershell/module/nettcpip/new-netroute), [OpenSSL verify](https://docs.openssl.org/1.0.2/man1/verify/).

## Дополнение: 0.1.15 — фиксация CI и TLS

0.1.14 merge cdda085396441e91b5798875ac22ed71d8fbc157: PR #29 CI 49252900438, Stack 49252900513, CodeQL 49252900378 PASS; main CI 49253290693, CodeQL 49253290706, Stack 49253290731 PASS. 188 тестов/24 предупреждения на восьми комбинациях; SCA PARTIAL 24/26 Linux, 25/27 Windows, без известных находок в проверенных пакетах. Main Stack Linux 3.11 и Windows 3.11 подтвердили inventory digest 3f448afda2142235e9a7913dc33888dbef6fc01f07153e9b92d53a66fe255352 и a5134110687e8205731b673a3a3a5fa759237daaf46dd78de5e2d4670297d8d7. По пользовательскому журналу локальный host route /32 выбран через физический Wi-Fi вместо v2RayTun, TLS_EXIT=1 с одинаковым unable to get local issuer certificate до/после, ROLLBACK=OK. Это свидетельство пользователя, не независимый захват сети: прямой системный маршрут не решил ошибку; VPN как единственная причина не подтверждён. Не публикуются локальные IP, шлюз и пути пользователя. CA не менялись; нужна диагностика цепочки, не отключение TLS. Документация банка о CA относится к указанным API, не подтверждает CA конкретного GitLab registry. Issue #20 открыт. TESSERA v0.1.1: повторно проверены blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK → TDK-LOCK-01 START и TDK-SDK-DIAG START, snapshot SHA256 4da44ab1c070f67972c9f65e517cbfd80e84ad470a26f9fb0509261c22fd9b5c; next_version 0.1.15. Constraints по фактическим версиями, отдельные PEP517 pins (poetry-core 2.5.0 выбран по PyPI, не предыдущий build evidence), строгая сверка установленного состава и pip report artifact ledger подготовлены. CI ещё требуется. Не доказаны независимый hash-lock, байтовая воспроизводимость wheel и безопасность build-only deps. [pip report](https://pip.pypa.io/en/stable/reference/installation-report/), [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/), [GitLab SSL troubleshooting](https://docs.gitlab.com/omnibus/settings/ssl/ssl_troubleshooting/), [T-Bank TLS](https://developer.tbank.ru/docs/tls-settings).

## Дополнение: 0.1.16 — предварительная проверка хешей

Main 0.1.15 5c67ba2ce20e510ae7964972aa6ebe56ea538dd7: CI 49257242855, Stack 49257242821, CodeQL 49257242898 PASS. TESSERA v0.1.1: сверены blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py реально запущен, READY_WORK: TDK-HASH-01 START и TDK-SDK-DIAG START, snapshot SHA256 47ae9830f457bd4f2cfd43a2d83bf6b7c1168f0674a5ef3228736fe8617b3c58; next_version 0.1.16. Восемь успешных job ledger извлечены из main Stack, по 24 публичных wheel Linux и 25 Windows, SDK source отдельно. 196 записей wheel (4×24+4×25), не 196 уникальных пакетов. Добавлены 9 тестов полноты manifests, предварительная проверка pip --require-hashes, sdist включает lock-файлы. Build-only/SCA и локальный wheel не покрыты; не утверждается независимая аттестация или побайтовая воспроизводимость. Приёмка кандидата ожидается. Пользователь предоставил SslStream TLS_OK, POLICY=None, издатель Russian Trusted Sub CA, корень Russian Trusted Root CA для opensource.tbank.ru. Windows доверяет цепочке, Python ранее не смог её построить; точная причина различия ещё не установлена. VPN/CA не менялись. Выбрана диагностика через штатный Windows TLS, без отключения проверки, без установки SDK. Issue #20 остаётся открыт. Источники: https://docs.python.org/3.14/library/ssl.html ; https://curl.se/docs/sslcerts.html ; https://pip.pypa.io/en/stable/topics/secure-installs/ .

## Дополнение: 0.1.17 — нативный TLS Windows

PR #31 принят: 211 тестов × 8, CI 49260530311, Stack 49260530168, CodeQL 49260530067 PASS; merge 4ad679dfad7e84d5fc0d8b9e26663300c09634e6, main checks отдельно. TESSERA plan_tasks.py/next_version.py реально запущены после проверки Git blob SHA; snapshot SHA256 06fcf03a2f13823911208415948094973b215fd986e59d2aa4d8e30ea486f149, TDK-HASH-01 WAIT_CI, TDK-SDK-NATIVE START, 0.1.17. Выбран штатный curl Schannel вместо ослабления OpenSSL или добавления CA. Добавлено 13 синтетических тестов контракта, workflow registry расширен Windows/Linux. Пользовательский TLS_OK не подтверждает наличие wheel. Приёмка и локальный registry результат ожидаются. SDK 1.49.3 и правила TLS для broker RPC сохранены. Источники: https://curl.se/docs/sslcerts.html ; https://curl.se/docs/manpage.html ; https://docs.gitlab.com/api/packages/pypi/ .

## Дополнение: 0.1.18 — контроль сборки

PR #32: CI 49261383014, Stack 49261383128, CodeQL 49261382985 PASS, diagnostic 49261383052 сформирован (обе версии SDK BLOCKED на GitHub Linux/Windows). Merge b33eb8d1ac1240f15c865390acbb4162e9c4b54d, main проверяется отдельно. Пользователь сообщил timeout Invoke-WebRequest при скачивании raw.githubusercontent.com; локальный native probe не запускался. Подготовлена копия exact Git blob 22439f8607b595459db5038b31233c9154cab7a0, SHA256 84b45fa57909e7b98858709c6659ef59b1c5986c014f15027da61de966bff39b; локальный hash-object совпал, --help выполнен. Не менялись CA/VPN/SDK. TESSERA v0.1.1: повторно проверены blob SHA 31c1d5e8b6f3e9aaaf51abedaa819e49bd1cfc39 и 193dad05b6d78170bbd98eea65497e01d213eedc; plan_tasks.py exit 0 READY_WORK: TDK-BUILD-01 START и TDK-SDK-TRANSFER START, snapshot SHA256 db02be6086bf695aabb92c76b0e047454133f6dfb3a3b50e56745065eecdde4c; next_version 0.1.18. Подготовлены builder lock из 3 wheel, отдельный workflow повторной сборки devkit и текущего SDK, 5 тестов. poetry-core 2.5.0 wheel hash получен из PyPI; pip/setuptools из проверенного main target locks. Две копии tracked source, SDK source digest, фиксированный timestamp, разные hashseed, точные инструменты; сравнение SHA256 и ZIP integrity. Приёмка ещё требуется. Не менялись Stack/обычный CI и SDK pin. Не доказаны независимые сборки на разных машинах, SCA scanner hash lock, отсутствие сетевого поведения произвольных backend. Источники: https://pypi.org/project/poetry-core/2.5.0/#files ; https://pip.pypa.io/en/stable/topics/secure-installs/ ; https://pip.pypa.io/en/stable/reference/build-system/ ; https://reproducible-builds.org/specs/source-date-epoch/ .

## SDK 1.55.1: независимая статическая проверка / PR #34

- База main 7e4b54e63ee002cd9c94a2eea40b82c7fc26bda0; CI 49264731209, Stack 49264731320, CodeQL 49264731370, Build 49264731283 — PASS. PR #33 подтвердил повторяемость на каждой ОС, но не равенство хешей между ОС.
- USER_ATTESTED Schannel registry probe и независимая проверка прикреплённого wheel: SHA256 5264432718d17b87cb414f164d5c5e33c26cfd024d260e32042aebb465789179, 326841 байт, 130 файлов / 130 RECORD строк / 129 хешей + RECORD без хеша, 2284407 распакованных байт, 0 ошибок CRC, покрытия, хешей, размеров, путей и специальных типов при независимой проверке. AST всех 114 Python-файлов разобран; SDK не установлен и не импортирован, архив не публикуется. Точный скрипт PR #34 прошёл CI на прежнем SDK; независимая проверка реального wheel использовала отдельно написанный stdlib анализатор.
- В SDK 1.55.1 legacy Client/AsyncClient включает ErrorHub по умолчанию; потоковая ошибка UNAVAILABLE может отправлять last_message и tracking_id, Bearer-фильтр не обеспечивает полную редакцию. Альтернативный grpc/utils/clients.py по умолчанию проверяет релизы HTTP (5 s). Штатный devkit вызывает непосредственно create_channel и 4 unary-адаптера, минуя оба Client; это статическое наблюдение, не доказательство отсутствия egress. Все 8 требуемых имён методов и явно передаваемые поля request найдены. Утечка не установлена.
- В сравнении с pyproject SDK 1.49.3 requests добавлен как обязательный; contourpy, kiwisolver и pillow теперь обязательны. METADATA: 11 прямых зависимостей без extras на Python 3.11–3.14. Источник wheel poetry-core 1.9.0; исходный tag/commit не сопоставлен, source-build NOT_VERIFIED. Внешний доступ к GitLab source tag не получен; в анализаторе отсутствует iprotopy, runtime не запускался. Нужны отдельно точный исходный архив, lock/SCA новой матрицы, синтетические RPC/egress и разрешённый live smoke. Pin 1.49.3 не изменён.
- PR #34 прежний head 4d7735798bd3ae1d6b7b1b127cef3bea3cd11273: CI 49265910956, Stack 49265910954 (8 jobs), CodeQL 49265910947, Build 49265910968 PASS; после изменения версии нужны новые проверки. TESSERA v0.1.1 next_version.py blob 193dad05b6d78170bbd98eea65497e01d213eedc проверен и исполнен в Linux: 0.1.18 → 0.1.19. Источники: https://developer.tbank.ru/invest/release/new_sdk_repo ; https://packaging.python.org/en/latest/specifications/binary-distribution-format/ .

## Независимая Windows-приёмка и блокеры SDK 1.55.1

14.12.2026. Приложенный отчёт Codex владельца, SHA-256 `5db8f94170f6a5d7bf8aa9811ee1604cc021adbbd5ae1e1d210b74f5978f67b6` независимо проверен. Содержание — USER_ATTESTED, не повторное выполнение Windows агентом GitHub; сырые локальные журналы не предоставлены. Локальный main чистый после fast-forward, SDK 1.49.3 сохранён. Python 3.11.15 и 3.14.11: main 947e10b623ef49d12e894735e8e1219d7bb738a9 — 251/251 тестов в каждой среде; #35 7ed883626995c881ea6b6dfbb7252a8c870b4504 — 270/270; #36 83612637dd259b3abe13b7f75b9fd117358d694a — 268/268. 1578 выполнений тестов, не уникальных тестов. Bootstrap, inventory, pip check, сборки и проверка архивов прошли в заявленной области; 24 deprecation warnings. Базовый SCA 25/27, PARTIAL. Windows egress/live, 3.12/3.13 локально и совместимость потребителей не доказаны. Отчёт содержит Git blob SHA в колонке SHA-256 (ошибка подписи) и exit 0 при SCA FAIL; исходный audit_environment.py на main возвращает 1 при FAIL, поэтому точная причина несогласованности wrapper/журнала остаётся NOT_VERIFIED, FAIL не отменяется.

PR #36: точный инструмент compare_sdk_source подтверждён локально, 17 targeted tests и дополнительные отрицательные пробы ZIP/CRC/duplicate/missing/traversal. RECORD_VERIFIED (130 строк, 129 хешей); SOURCE_CONTENT_MISMATCH exit 2: 125/126 файлов, 114 Python-файлов идентичны; отличающийся TLS PEM (source 1/wheel 3 сертификата) и [project].version 1.51.0 против [tool.poetry].version 1.55.1. Содержимое сертификатов и внутренние имена не публикуются. Upstream explanation/source-build остаются BLOCKED.

PR #35: разрешённый набор 32/32 проверен SCA в двух отдельных окружениях, 42 записи advisories в каждом — Pillow 12.3.0; число записей не равно числу независимых первопричин. CVE-2026-112394, CVE-2026-112396, CVE-2026-128066 подтверждены публичными advisory; fix 13.0.0, вне требования SDK >=12,<13. Не изменять требования SDK и не игнорировать findings. #35 оставлен draft/BLOCKED; добавлен отдельный fail-closed SCA разрешённых точных версий без установки кандидата (HEAD bff19db18b7563af20de32fcdee872f878bc701c, новая приёмка отдельно). Независимый #36 выбран для следующей микроверсии 0.1.20 по TESSERA; #35 потребует переоценки версии после обновления базы. Никаких токенов, live RPC, смены SDK или релиза.

Источники: https://github.com/advisories/GHSA-4558-3h8r-v8xp ; https://osv.dev/vulnerability/GHSA-4rr5-89j8-mwwm ; https://github.com/advisories/GHSA-wqgw-9xfh-qf2g ; https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html .

## Автоматизированный Windows WFP audit и план SCA toolchain

- Main d7381fa3f27dd24729afdb93e44c31ebd5b774e7 (0.1.20): post-merge CI 49287130280, Stack 49287130279, CodeQL 49287130516, Build 49287130294 PASS. SDK pin 1.49.3 сохранён.
- PR #37 5fe5baf768ee44ed14dc76ee24fdd0e381bf8579: CI 49311438481, Stack 49311438542, CodeQL 49311438343, Build 49311438269, Windows WFP 49311438675 — PASS. Job 151729769195: control 2 loopback allowed и 1 non-loopback blocked (RFC 5737, WSAEACCES), SDK 30 passed, 24 warnings, 42 loopback allowed, 0 loopback blocked, 0 non-loopback allowed/blocked. Scoped firewall rule и audit policy восстанавливаются в finally; проверка выполнена на disposable GitHub-hosted runner, не на компьютере владельца. IPv6 negative control, DNS/service/child-process coverage, broker TLS/live и общий sandbox не подтверждены. В штатный SDK не внесено изменений. 17 синтетических тестов классификатора. Назначен кандидат 0.1.21 по алгоритму TESSERA v0.1.1; требуется CI нового HEAD.
- PR #38 a23db533cb0ab56e7fd8c740d91b50c5d38fb5f2: отдельный автоматический dry-run план hash-lock самого SCA toolchain (pip-audit 2.10.1, pip 26.3.1, setuptools 84.2.1, Windows/Linux CPython 3.11–3.14), без установки/утверждения lock. CI запущен; version не резервируется. #35 остаётся BLOCKED (Pillow); базу/версию переоценить после независимых интеграций. Источники: https://learn.microsoft.com/en-us/windows/win32/fwp/auditing-and-logging ; https://pip.pypa.io/en/stable/reference/installation-report/ .

## 0.1.22 — SCA toolchain integration

- Main 0.1.21 be5f8ad23ee4be7d3f3a371f43336d68f6ff45b7: post-merge CI 49314294061, Stack 49314293989, CodeQL 49314293963, Build 49314294098, WFP 49314293866 PASS.
- PR #38 verification head 35ca0a282507820110f48537be24141c688c8c42, run 49315015675: 8/8 OSV controls, hash installs, exact inventory, PyPI advisory checks; 236 target rows, 0 known findings/skips. Ledger committed. Integration head 23502d710d2d19914df9ad2845a63b67d2665d02 all six workflows PASS: CI 49315908915, Stack 49315908874, CodeQL 49315908912, Build 49315909014, WFP 49315908910, SCA 49315908898. Stack scanner OSV 8/8 clean, target SCA Linux 24/26, Windows 25/27, PARTIAL due to two known unindexed distributions; no unexpected skips. No SDK pin change. Version 0.1.22 assigned by reviewed TESSERA v0.1.1 work algorithm; new HEAD requires CI.

## 0.1.23 — аудит контракта зависимостей SDK

- Main 0.1.22: `27c4665046018d08d32fff808621e35f63fec85b`, PR #38 принят, точный кандидат `ab73b6066fda9273ba0efa2ae47d454c4d37e80b` — 6/6 workflow PASS. Post-merge CI 49320123189, Stack 49320121944, CodeQL 49320121796, Build 49320122819, WFP 49320121902 — PASS. Штатный Stack использует hash-locked SCA; SDK 1.49.3 сохранён. Исторический SCA SDK/devkit PARTIAL.
- PR #39 синхронизирован без force-push, `7e1c6e0de2cfe18412bf69e332898293f709e487`: CI 49320479210, Stack 49320479364, CodeQL 49320479176, Build 49320479165, WFP 49320479581 — PASS. Exact local source blobs `d2d8f4c5558ec48d8936f676871058c2f2d68f55` и `329158446ef33c161a74569744cfab395d0d2efa` проверены Git hash-object; инструмент запущен на приложенных pinned ZIP/wheel в Linux sandbox с packaging 25.0 (CI 26.4), exit 2 DEPENDENCY_CONTRACT_MISMATCH. 20 контекстов маркеров, во всех три лишние зависимости contourpy/kiwisolver/pillow, 0 missing, 0 changed нормализованных спецификаторов/feature sets общих зависимостей, extra all совпадает. Python 3.11–3.14: 8→11 base, 12→15 all. PEP 621 >=3.8 отличается от Poetry ^3.8.1 и wheel >=3.8.1,<4.0.0. Это выборочное сравнение, не все версии/ОС/extras, не установка или аттестация. Upstream fix poetry-core #830 (https://github.com/python-poetry/poetry-core/pull/830) — вероятная причина optional drift; отдельный контролируемый эксперимент сборщиков ещё не проведён. TLS mismatch и Pillow SCA остаются BLOCKED, #35 не принимается. Следующая версия по TESSERA work algorithm — 0.1.23, свежие проверки обязательны.

## 0.1.24 — эксперимент Poetry optional drift

- Main 0.1.23 `134cdc9af7b47a1c33ea8207f1efb2aae94f719c`: #39 accepted, 5/5 pre-merge and post-merge workflows PASS (CI 49323351018, Stack 49323351043, CodeQL 49323350950, Build 49323351105, WFP 49323350990). SDK pin 1.49.3 сохранён.
- PR #40 `5b42c16c8d22a07855927d4d115fe9ea3fbbdb86`, все 6 workflow PASS. Эксперимент 49323675780: Linux job 151773543753, Windows job 151773543265 — OPTIONAL_DRIFT_REPRODUCED. Fixture SHA-256 b27f10aa03288b23fc6485057cad1a5d40245c63163d6402c86811911777f68f, payload c069760dfc9c96619a36d916ce0f90f22c6beed21d14c65f99b2f191b8726e25 одинаковы в обоих окружениях/сборщиках. 1.9.0: Pillow (>=12.0.0,<13.0.0) без marker; 2.1.0: отсутствует; requests обязательный, colorama extra feature в обоих. Сами wheel отличаются (Linux 78b6da4d82ba487e3a90688eb1cd93f8a718ef458b23d544b25a5ac7e61c2fcd / 89cfe940e154a0b870448bc06d680c04cc8d49f073f8bfeebb539358215bd228; Windows 3e53501aaac88afe4e640eebb124a275e64ddf12e3eca8bb005b6362be5a504c / 8226bdc1a0f08bd59ce8341e734c97704332ad51474ebedd29ace80c66fa7301). Установлены только два исторических backend в отдельных disposable venv, SDK и runtime зависимости не устанавливались. Механизм optional drift воспроизведён, конкретная сборка издателя и PEM остаются NOT_VERIFIED; #35 BLOCKED. Кандидат 0.1.24 по TESSERA work algorithm, CI повторить.
- PR #41 `d0e95f880f0b165b69d023d3e78cf96543474c33`: следующий независимый шаг TDK-BUILD-01 — hash-pinned local wheelhouse, позитивный/негативный build control, --no-index --find-links для Stack/WFP PEP517. CI pending, версия не зарезервирована. Не полноценный network sandbox; floating CI и пользовательский bootstrap без изменений.

## PR #41 — закрытый wheelhouse build tools

- #40 0.1.24 объединён в main `003843161c9d4908041934d291627bf1812df9bf`, кандидат `8dfa5cc8a09631ca1bad30f6888e6b5e3b811641` все 6 workflow PASS: CI 49324595721, Stack 49324595609, CodeQL 49324595550, Build 49324595560, WFP 49324595654, experiment 49324595569. Post-merge отдельно.
- #41 предыдущий HEAD `d0e95f880f0b165b69d023d3e78cf96543474c33` 5/5 workflow PASS: CI 49324383333, Stack 49324383115, CodeQL 49324383106, Build 49324383206, WFP 49324383150. Во всех 8 Stack jobs и WFP job 151776105305 извлечены BUILD_WHEELHOUSE PASS, 3 совпадающих SHA-256, missing_backend_rejected=true, pinned_backend_build=true. Синхронизация без force-push с 0.1.24, новые проверки обязательны; версия пока не назначена. SDK pin unchanged, local machine not modified, no release.

## 0.1.25 — build wheelhouse

- Main 0.1.24 `003843161c9d4908041934d291627bf1812df9bf`: CI 49325078436, Stack 49325078458, CodeQL 49325078293, Build 49325078578, WFP 49325078316 PASS.
- PR #41 `b56449d54e78b39d427bf7f7ce6026aa8be44581`: CI 49325259498, Stack 49325259597, CodeQL 49325259573, Build 49325259469, WFP 49325259520 PASS. Previous 9/9 wheelhouse controls recorded above. Candidate 0.1.25, fresh CI required. SDK 1.49.3 unchanged. Ordinary CI and user bootstrap remain separate. No release.

## Унификация установки CI/Stack

- Main 0.1.25 `02f93a0973cc333ed1c4dc380c3b21d967aee43f`: #41 принят после 5/5 PASS точного кандидата `ffc750f7fabad489240fdb4be19ccff3b8f055fe`: CI 49329698095, Stack 49329698133, CodeQL 49329698130, Build 49329698123, WFP 49329698218. Main post-merge отдельно.
- Следующая задача: общий `install_ci_target.py` для CI/Stack, единая hash-lock/PEP517/inventory процедура, проверка SHA wheelhouse после SDK/devkit; чистые venv, сохранение имён обязательных jobs. Обычный bootstrap smoke и WFP отдельно. Кандидат не резервирует новую версию; приёмка текущего HEAD необходима. SDK pin unchanged.

## 0.1.26 — общая установка CI/Stack

- Main 0.1.25 `02f93a0973cc333ed1c4dc380c3b21d967aee43f`: post-merge CI 49330282794, Stack 49330282988, CodeQL 49330282581, Build 49330282720, WFP 49330283005 PASS.
- PR #42 `86f40d4c0a3199e7e2997bd80b585b7ce085e156`: CI 49330461597, Stack 49330461672, CodeQL 49330461595, Build 49330461677, WFP 49330461736 PASS. Из журналов: CI_TARGET_SETUP PASS 10/10 (2 CI + 8 Stack), 350 passed/24 warnings в каждом из 8 полных suites (2800 выполнений, не уникальные тесты), bootstrap smoke 2/2, Linux egress 30 tests/21 loopback/0 non-loopback, отрицательный контроль сработал. Закреплённый venv CI/Stack, WFP отдельный, bootstrap smoke сохраняет floating user path. TESSERA work increment 0.1.25 -> 0.1.26; новый HEAD требует CI.
- PR #43 `2f64e0b73a6b673d50ef872558390021b3d97ec7`: независимый TDK-PERF-02, concurrent GetAccounts loopback с отдельной thread-owned session на worker, warmup barrier, latency и aggregate wall throughput, channel cleanup; CI pending. Нативная память, TLS/live не измерены. SDK pin unchanged, no release.

## Branch hygiene / PR #43

- Main 0.1.26 `1b9f88e500a46b775773f6710191485528c004eb`: #42 merged after 5/5 PASS; post-merge CI 49338209383, Stack 49338209454, CodeQL 49338209384, Build 49338209647, WFP 49338209456 PASS. #43 prior head `2f64e0b73a6b673d50ef872558390021b3d97ec7` 5/5 PASS, rebased without force-push; full benchmark added to CI.
- Remote inventory: 37 heads, 42 historical PRs, no further pages. 31 exact merged heads at observation, two closed superseded Dependabot #11/#12 (4.39.5 vs main 4.39.6), three open PRs, protected main. Native delete_branch_on_merge=false. #42 merged; #35 closed unmerged/deferred, exact head bff19db18b7563af20de32fcdee872f878bc701c, Issue #20 remains BLOCKED; archive before deletion. #43 last active PR. Connector lacks branch deletion/admin settings write. Owner-run cleanup algorithm and policy added; no remote refs deleted yet, no extra privileged workflow. Atomic lease negative/positive control passed in disposable local Git repository; real apply not run. Local worktrees untouched. SDK 1.49.3 and published release unchanged.

## 0.1.27 — независимые read sessions и гигиена веток

- #43 exact head `4a59d9a5bc9cee9d74b9c44239d5947f5699e2ce` 5/5 PASS: CI 49339809439, Stack 49339809297, CodeQL 49339809502, Build 49339809389, WFP 49339809226. CI 366 passed/24 warnings на каждой ОС. Восстановление synthetic bundle с уникальным коммитом, git fsck и exact refs проверено тестом; атомарные deletion leases с отрицательным контролем отдельно проверены в synthetic Git repo. Actual GitHub deletion/settings not yet applied.
- Concurrent GetAccounts CI Linux job 151831613576 / Windows job 151831613258, 4 workers × 40 samples per mode, 164 RPC incl warmups and 164 per-call vs 4 per-worker channels, all closed. Linux per-call/reused median 3.668158/2.637786 ms, aggregate 1057.866/1466.790 RPC/s; Windows 3.28305/2.3919 ms, 1203.771/1637.244 RPC/s. Warmup simultaneous handlers peak 4, timed peak 1 on both OS/modes; this is concurrent-client workload, not demonstrated concurrent timed server handlers or stable production performance. Native memory/TLS/live unverified. No SDK pin change.
- 0.1.27 assigned using reviewed TESSERA work increment; fresh CI required. Last active PR #43. #35 closed/deferred, archive exact SHA before deletion; #20 remains open. Branch hygiene is WAITING_OWNER until native setting and remote deletion verified; no further feature branches until cleanup gate resolved.
