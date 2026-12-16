# Разработка

[Русский — оригинал](DEVELOPMENT.md) | [English](DEVELOPMENT.en.md)

## Назначение и окружение

Devkit — общий слой интеграции; прикладная логика остаётся в отдельных проектах. Требуются Python 3.11+, Git, доступ к закреплённому архиву SDK на GitHub, PowerShell для Windows-примеров. SDK 1.49.3, коммит 5b3bcca6 и хеш архива закреплены.

~~~powershell
Set-Location "<repository-directory>"
python -m venv .venv
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pip install --upgrade pip
& $PY -m pip install -r requirements.txt
& $PY -m pip install -r requirements-dev.txt
& $PY -m pip install -e .
~~~

На Linux используйте .venv/bin/python. Не понижайте системные версии и не меняйте SDK без проверки совместимости.

## Проверки

~~~powershell
& $PY -m pytest
& $PY -m compileall -q src tests
& $PY -m pip check
git diff --check
git status --short
~~~

На 14.12.2026 исходный CI 0.1.1 подтвердил 79 тестов и 16 предупреждений на Windows и Linux; 61 тест — историческая база 0.1.0. Это не неизменный контракт. Для целевых проверок используйте:

~~~powershell
& $PY -m pytest tests/test_client.py -q
& $PY -m pytest tests/test_config.py -q
& $PY -m pytest tests/test_mapper.py -q
& $PY -m pytest tests/test_doctor.py -q
& $PY -m pytest tests/test_instruments.py -q
& $PY -m pytest tests/test_scaffold.py -q
& $PY -m pytest tests/test_bootstrap.py -q
~~~

Цикл: инвентаризация → малое изменение → целевые тесты → полная регрессия по риску → compileall и pip check → diff и индекс → коммит → обязательный CI. До и после staging проверяйте git diff --check и git diff --cached --check. Не добавляйте .env, базы, временные каталоги и вложенные репозитории.

## Контроль корня и временных ресурсов

Из Git checkout выполняйте `python -B tools/check_root.py` после операций и перед коммитом. Read-only gate проверяет имена и типы объектов первого уровня, включая ignored/untracked. Профиль development допускает .env и .venv без чтения содержимого; CI использует checkout, installed, tested и built; build и dist в корне запрещены. Установка CI, bootstrap smoke и проверка wheel/sdist работают с временными копиями отслеживаемых файлов вне checkout, без ignored/untracked. После тестов допускается .pytest_cache. Локальный development-профиль по-прежнему допускает обоснованные build/dist. Код 0 — PASS, 1 — несовпадение, 2 — BLOCKED. `--details` показывает имена для приватной диагностики; не переносите их в публичные логи. Не удаляйте неизвестные объекты автоматически. Проверка не рекурсивна, не измеряет размер и не заменяет TESSERA Project Cleanup. Фиксируйте существенные решения и доказательства в соответствующих PR и актуальной дорожной карте; отдельный журнал проблем не ведётся.

## Клиент и SDK

При новом read-only методе изучите официальную спецификацию и фактическую сигнатуру SDK, поля запроса и ответа, определите собственную модель, добавьте mapper и клиент, fake-service тесты, затем целевую и полную регрессию. SDK использует dataclass-подобные структуры; проверяйте inspect.signature и dataclasses.fields, не предполагайте protobuf DESCRIPTOR.

Mapper не содержит бухгалтерских правил, налогов, стратегии или хранения. Преобразование units и nano в Decimal не должно проходить через float. Только read-only методы. Повторять автоматически допустимо лишь UNAVAILABLE; UNAUTHENTICATED, INVALID_ARGUMENT, PERMISSION_DENIED и лимиты — без повторов по умолчанию. См. [снимок контракта](TINVEST_API_BASELINE.md).

## Doctor

Проверяйте сокрытие токена, различение ошибок настройки и сети, явный выбор при нескольких счетах, exit code. Тесты без настоящего счёта. Реальный smoke только с разрешённым read-only токеном:

~~~powershell
tinvest-devkit doctor --env "<application-directory>/.env"
~~~

READY — отсутствие ошибок и предупреждений, READY WITH WARNINGS — отсутствие блокирующих ошибок; оба возвращают 0, NOT READY — 1. Не публикуйте реальные ID, токены и финансовые сведения.

## Scaffold и bootstrap

Scaffold детерминированно генерирует только файлы, без сети, .venv, секретов и API-вызовов. Используйте tmp_path. Проверка scaffold: временный destination, new --no-bootstrap, структура и pyproject, стартовый код, отсутствие реального .env, затем безопасное удаление временного каталога.

Bootstrap отделён от scaffold; используйте BootstrapCommand и fake runner. Изменения bootstrap требуют независимого временного проекта: venv, зависимости, editable devkit и новый пакет, Git при необходимости, pytest и compileall. Не записывайте абсолютный локальный путь devkit в исходники нового проекта. Bootstrap устанавливает тестовые зависимости из requirements-dev.txt — единого источника версии pytest. CI запускает tools/bootstrap_smoke.py в отдельном временном каталоге на Windows и Linux, сверяет версии установленных пакетов, pip check, pytest, compileall, Git main и отсутствие реального .env. Это не брокерский smoke.

~~~powershell
tinvest-devkit new MyProject --destination "<temporary-directory>"
tinvest-devkit new MyProject --no-bootstrap
tinvest-devkit new MyProject --no-git
~~~

CLI связывает doctor, scaffold и bootstrap, не реализует преобразование брокерских данных или учёт.

## Документация, предупреждения и Git

Обновляйте README, архитектуру, разработку, безопасность, диагностику и CHANGELOG при изменении соответствующего поведения. Русский оригинал и английский перевод изменяйте согласованно; см. [содержание и правила](INDEX.md). Не изменяйте исторические доказательства задним числом. MANIFEST.in включает обе языковые версии в исходный дистрибутив; CI проверяет wheel и sdist без добавления документации в runtime-пакет.

SDK 1.49.3 выдаёт DeprecationWarning для структур с FIGI; проверяйте источник, не подавляйте предупреждения до диагностики. Политика строк: LF для .py/.md/.toml/.ini, CRLF для .ps1/.cmd/.bat; не нормализуйте весь репозиторий без необходимости.

Временные проекты, случайные вложенные .git, реальный .env и артефакты сборок не должны попасть в индекс. Перед коммитом проверьте тесты, compileall, diff, индекс, отсутствие секретов и короткое естественное сообщение по фактическому изменению. При необходимости feat/fix/test/docs/chore/refactor, но префиксы не заменяют смысл.

~~~powershell
git status
git log --oneline --decorate --graph -10
~~~

Перед push сохраните проверяемое состояние. Main защищён: PR, успешные Windows/Linux CI и CodeQL; не обходите правила. При наличии чужих изменений сохраняйте их, не требуйте чистоты ценой потери работы.

[Содержание](INDEX.md) | [Диагностика](TROUBLESHOOTING.md)

## Проверка стека и SCA

Workflow Stack проверяет восемь комбинаций Windows/Linux и Python 3.11–3.14. Python 3.11, 3.12 и 3.13 находятся на стадии security-only, плановый конец поддержки — октябрь 2027, 2028 и 2029 соответственно ([статус CPython](https://devguide.python.org/versions/)). Минимальная версия не изменена. Stack создаёт чистое целевое venv, проверяет pip check и запускает регрессию 3.12–3.14; обязательный CI отдельно проверяет обе ОС на 3.11. Аудит всех восьми окружений выполняется через tools/audit_environment.py с pip-audit==2.10.1 в отдельном временном venv. Сканер получает только метаданные установленных пакетов из путей целевого окружения; состояние сверяется до/после. STACK_SNAPSHOT, STACK_INVENTORY_SHA256 (канонические имена/версии) и STACK_AUDIT сохраняются в журнале. Известные уязвимости и неожиданные пропуски дают ошибку; пропуск исходного SDK/devkit явно PARTIAL. Не применяются --fix или --ignore-vuln. Digest инвентаря не удостоверяет байты wheel и не гарантирует воспроизводимость сборки. [Repeatable installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/) и [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/) требуют отдельного контроля всех артефактов и платформ. Фиксация транзитивных зависимостей остаётся отдельной задачей. Stack — дополнительный workflow, не изменение Rulesets. Используйте только доверенное одноразовое окружение без секретов.

## Измерения RPC

В доверенном checkout после установки зависимостей: `python tools/benchmark_rpc.py --samples 200`. Стенд использует фактический TInvestReadClient, SDK request-adapter и непустой GetAccountsResponse, gRPC сервер только 127.0.0.1 и искусственные credentials. Два режима чередуются: канал на вызов (создание и закрытие входят в измерение) и один переиспользуемый канал (создание и закрытие вне измерения). По одному прогревочному RPC каждого режима исключено из latency. 200 samples на режим; median, P95/P99 nearest rank, последовательная пропускная способность = count/sum(duration), CPU процесса (клиент и локальный сервер). Проверяются все ответы, число RPC/каналов и закрытие. Это не нагрузочный тест брокера, не TLS, не замер памяти/диска и не конкурентный throughput; CI runner шумен, порога скорости нет. С 0.1.11 режим reuse измеряет явный публичный контекст session(); штатная политика канала на вызов сохранена. Рекомендации: [gRPC performance](https://grpc.io/docs/guides/performance/), [лимиты Т-Банка](https://developer.tbank.ru/invest/intro/intro/limits). Не выполняйте нагрузочные проверки на реальном API без отдельного разрешения и учёта лимитов.

## Проверка официального wheel SDK

Из доверенного checkout запустите `python tools/probe_sdk.py --version 1.55.1`. При отсутствии подходящего wheel отдельно проверьте 1.55.0. Скрипт использует только стандартную библиотеку Python, читает публичный индекс проекта 238, ищет точный non-yanked universal wheel, сверяет SHA-256 в ссылке и пути GitLab с байтами скачанного архива и Name/Version в METADATA. Ничего не устанавливает, не распаковывает на диск и не запускает код из wheel. Требуются доступ к официальному HTTPS-реестру и доверенные корневые сертификаты; не отключайте TLS, не добавляйте токены и не меняйте сетевую политику. Вывод SDK_PROBE: REGISTRY_BYTES_VERIFIED (только реестр и байты, не source-build attestation), BLOCKED (нет доступа/подходящего файла, exit 2), REJECTED (несогласованное или недоверенное свидетельство, exit 1). --report-only позволяет диагностическому workflow завершиться успешно при BLOCKED, но не превращает его в доказательство артефакта. Раздельно нужны source comparison, проверка совместимости, egress и live read-only smoke. Не меняйте закреплённый SDK по одному этому результату. [Официальная документация SDK](https://developer.tbank.ru/invest/release/new_sdk_repo), [GitLab PyPI API](https://docs.gitlab.com/api/packages/pypi/), [Simple API](https://packaging.python.org/en/latest/specifications/simple-repository-api/).

## Независимая проверка egress

Linux CI после установки зависимостей создаёт одноразовый network namespace без внешних интерфейсов, поднимает только lo, сбрасывает привилегии через setpriv и запускает tools/check_egress.py с чистым окружением. Отрицательный контроль обращается к документационному адресу 192.0.2.1 только внутри изолированного namespace и обязан получить ошибку; strace должен увидеть попытку. Затем проверяются реальные синтетические SDK RPC, включая ошибку без monkeypatch Sentry, контекстное логирование и benchmark. Необнаруженный loopback, внешняя попытка или неразобранный INET-адрес дают FAIL. Сырые trace-файлы удаляются из временного каталога, в CI только числа. Это проверка конкретной Linux среды и выбранных syscall; Unix sockets, переданные файловые дескрипторы, внешние интеграции и другие сценарии не являются доказанно изолированными. [Linux network namespaces](https://man7.org/linux/man-pages/man7/network_namespaces.7.html), [strace](https://man7.org/linux/man-pages/man1/strace.1.html), [Python logging](https://docs.python.org/3.11/library/logging.html). Скрипт registry probe теперь выводит фиксированную категорию транспортной ошибки и числовой код; сырой reason не печатается.

## Фиксированный состав CI (0.1.15)

constraints-ci.txt содержит точные версии по восьми окружениям main 0.1.14; colorama применяется только на Windows. constraints-build.txt отдельно фиксирует setuptools 84.2.1 и poetry-core 2.5.0 (выбрана опубликованная версия для SDK, а не утверждение о ранее установленной build dependency). Stack устанавливает pip/setuptools, зависимости с ограничениями и PEP 517 build constraints в свежем venv. Индексные зависимости должны быть wheel, прямой архив SDK остаётся закреплён существующим URL и SHA-256. tools/check_inventory.py сравнивает полный набор установленных имён/версий с constraints и pyproject, проверяет покрытие двух pip --report, отклоняет неожиданные origin, yanked и отсутствующий digest, подтверждает существующий hash SDK. Вывод PINNED_INVENTORY содержит хеши, сообщённые pip; это не независимая проверка байтов всех wheel и не утверждённый hash-lock. Build-only пакеты, локальный wheel devkit и инструменты SCA не включены в этот ledger. Не меняются минимальный Python, публичные runtime-ограничения и bootstrap. Для обновления CI pins необходимы review, повторная матрица и SCA; обязательный обычный CI 3.11 остаётся отдельно с незакреплёнными транзитивными версиями для обнаружения регрессий. [pip constraints](https://pip.pypa.io/en/stable/user_guide/), [installation report](https://pip.pypa.io/en/stable/reference/installation-report/), [secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/), [poetry-core 2.5.0](https://pypi.org/project/poetry-core/2.5.0/).

## Проверка заранее закреплённых хешей (0.1.16)

locks/ содержит восемь списков публичных wheel для GitHub-hosted Windows/Linux x86-64 и Python 3.11–3.14. Источник каждого списка — PINNED_INVENTORY успешного main Stack 49257242821, указан job ID. pip --require-hashes --no-deps --only-binary=:all: проверяет ранее закреплённые SHA-256 перед установкой. Исходный SDK установлен отдельно с прежним SHA-256, без зависимостей; затем локальный devkit, pip check, точная сверка инвентаря и SCA. Это не независимая аттестация издателя, не hash-lock изолированного PEP517 backend или SCA scanner и не побайтовая воспроизводимость сборки. Обновление lock требует отдельного review; не использовать этот набор для произвольных архитектур. [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/).

## Нативная диагностика TLS Windows (0.1.17)

На Windows, если SslStream успешно проверяет сертификат, но Python/OpenSSL возвращает TLS_CERTIFICATE, используйте `python tools/probe_sdk.py --version 1.55.1 --windows-native`. Требуется системный System32/curl.exe с Schannel версии 8.4 или новее. При отсутствии подходящей версии диагностический результат BLOCKED; не заменяйте исполняемый файл или CA автоматически. В режиме native curl конфигурационные файлы и прикладные прокси не используются, VPN/системные маршруты не изменяются; переадресации запрещены, проверка сертификата/имени и стандартная revocation policy Schannel сохраняются. Ограничены время и объём; URL проверяется прежним allowlist, wheel сверяется с digest реестра и METADATA. Временные файлы удаляются; ничего не устанавливается. При BLOCKED для 1.55.1 отдельно можно проверить 1.55.0; REJECTED требует расследования, а не fallback. Доверие Windows к цепочке не доказывает безопасность SDK. [curl TLS](https://curl.se/docs/sslcerts.html), [GitLab PyPI API](https://docs.gitlab.com/api/packages/pypi/).

## Повторная сборка wheel (0.1.18)

Отдельный workflow Build reproducibility подготавливает одноразовый venv с locks/build-tools.txt (pip, setuptools, poetry-core). Все три wheel проверяются по SHA-256; poetry-core hash из [PyPI](https://pypi.org/project/poetry-core/2.5.0/#files). tools/reproduce_wheel.py проверяет точный состав builder, состояние tracked checkout, скачивает только закреплённый исходный архив SDK и проверяет его digest. Затем две независимые копии tracked source и SDK-архива собираются с SOURCE_DATE_EPOCH из Git commit, PYTHONHASHSEED 1/2, --no-deps --no-index --no-build-isolation. Сверяются имя, SHA-256, размер и количество ZIP entries; несовпадение даёт FAIL. Временные файлы удаляются, wheel не устанавливаются. Это повторяемость на одном runner/интерпретаторе, не равенство между ОС, не независимая аттестация и не sandbox произвольного backend. Не меняет основной Stack/CI, SCA scanner и стандартную установку. [pip build interface](https://pip.pypa.io/en/stable/reference/build-system/), [SOURCE_DATE_EPOCH](https://reproducible-builds.org/specs/source-date-epoch/).

## Закреплённый SCA-инструментарий (0.1.22)

`locks/sca/` содержит восемь проверенных наборов wheel SHA-256 для CPython 3.11–3.14 Windows/Linux x86-64, 236 целевых записей. `observations.json` хранит исходный кандидат; `verification.json` привязывает проверку к точному HEAD и job ID. `tools/audit_environment.py` выбирает соответствующий набор через `tools/sca_lock.py`, требует согласованного ledger и хеша, делает свежий OSV querybatch с известным уязвимым контролем Jinja2 (не устанавливается), затем устанавливает сканер в отдельный venv по hash-lock, проверяет pip check и точный инвентарь до/после сканирования. Неполные ответы и неожиданные пропуски блокируют проверку; fallback на плавающие зависимости отсутствует. `tools/plan_sca_toolchain.py --observe` формирует лишь наблюдение, не изменяет lock. Изменения требуют повторной внешней SCA и матрицы `tools.verify_sca_toolchain`. В OSV передаются только публичные версии сканера; штатный аудит приложения использует PyPI по существующей политике. Известные пропуски SDK/devkit сохраняют PARTIAL. OSV и PyPI могут иметь общие источники; ноль известных findings не доказывает безопасность или происхождение wheel.

## Сравнение контракта зависимостей SDK

`python -m tools.audit_sdk_dependency_contract SOURCE.zip SDK.whl --commit COMMIT --version VERSION --source-sha256 SHA --wheel-sha256 SHA` проверяет закреплённые архивы без установки, читает legacy `[tool.poetry.dependencies]`, extras и `Requires-Dist` через packaging. Сравнение ограничено явными Python-профилями (включая patch-границу 3.8.6), базовым набором и каждым отдельным общим extra; не является доказательством эквивалентности всех маркеров/комбинаций или результатом pip resolver. Неподдерживаемые переменные/формы, прямые URL и пересекающиеся активные варианты отклоняются. Exit 2 — DEPENDENCY_CONTRACT_MISMATCH, exit 1 — REJECTED, exit 0 — SAMPLED_CONTRACT_MATCH (не attestation). RECORD и проверка состава пакета отдельно. Реальные приложенные SDK 1.55.1 архивы независимо проанализированы в Linux sandbox с packaging 25.0: SHA-256 и CRC подтверждены; 20 sampled contexts (10 Python versions × base/all) имеют три добавленные обязательные зависимости contourpy, kiwisolver, pillow, нет missing и различий наборов нормализованных спецификаторов общих зависимостей. Python 3.11–3.14: 8→11 base, 12→15 all. PEP 621 requires-python >=3.8 отличается от Poetry ^3.8.1 и wheel >=3.8.1,<4.0.0. Python 3.15.0 — синтетический профиль маркеров, не runtime test. Результат независимо воспроизведён точным инструментом (Git blobs проверены, packaging 25.0, exit 2); CI использует синтетические fixtures. См. https://packaging.python.org/en/latest/specifications/core-metadata/ , https://packaging.pypa.io/en/stable/markers.html , https://python-poetry.org/docs/dependency-specification/ . Возможная причина optional drift — исправление poetry-core #830, но конкретная сборка издателя не подтверждена. SDK pin не меняется.

## Контрольный эксперимент Poetry-core

`python tools/reproduce_poetry_optional_drift.py --experiment` предназначен только для одноразового GitHub-hosted runner. В двух отдельных venv устанавливаются исключительно закреплённые wheel сборщиков 1.9.0 и 2.1.0; идентичный синтетический fixture собирается без установки SDK, fixture или объявленных runtime-зависимостей. Проверяются SHA-256 payload, generator, имя/версия, CRC, обязательный requests и colorama в extra feature. Результат OPTIONAL_DRIFT_REPRODUCED требует обязательного Pillow в старом wheel и его отсутствия в новом. Exit 2 — гипотеза не воспроизведена; exit 1 — BLOCKED. Источники хешей: https://pypi.org/project/poetry-core/1.9.0/ и https://pypi.org/project/poetry-core/2.1.0/ ; исправление #830 https://python-poetry.org/history/ . Эксперимент не является аттестацией издателя или sandbox для произвольного backend; не заменяет проверку PEM и SCA.

## Проверенный wheelhouse сборочных зависимостей

В Stack и Windows WFP `tools/prepare_build_wheelhouse.py --destination` создаёт новый прямой каталог RUNNER_TEMP только на GitHub-hosted runner. Из `locks/build-tools.txt` скачиваются ровно три wheel (pip, setuptools, poetry-core), `--require-hashes --only-binary=:all: --no-deps`; повторно сверяются состав и SHA-256 каждого файла. Синтетическая PEP517 сборка с пустым wheelhouse должна завершиться отсутствием обязательного setuptools, с проверенным — создать ожидаемый wheel. Штатные установки SDK и devkit сохраняют PEP517 isolation и constraints, но используют `--no-index --find-links` на проверенный wheelhouse. Прямой pinned SDK URL и отчёт pip остаются прежними. Это закрытый набор индексных build-tools, не OS network sandbox: прямые URL и backend code могут обратиться к сети. Floating CI и пользовательский bootstrap без изменений. См. https://pip.pypa.io/en/stable/topics/secure-installs/ и https://pip.pypa.io/en/stable/reference/build-system/ .

## Общая установка целевого CI-окружения

`python tools/install_ci_target.py --profile ci|stack` используется только на одноразовых GitHub-hosted runners. Общий алгоритм выбирает точный lock Windows/Linux x86-64 CPython 3.11–3.14, создаёт новый venv и каталог отчётов в RUNNER_TEMP, устанавливает wheel по хешам, проверяет сборочный wheelhouse перед и после обеих PEP517 установок, проверяет точный инвентарь и pip check. CI использует профиль 3.11, экспортирует путь выбранного Python для всех дальнейших шагов; Stack использует весь диапазон и отдельный host scanner. Обязательные имена jobs не изменены. Bootstrap smoke сохраняет независимую проверку обычного пользовательского пути с разрешением зависимостей; он не является hash-locked. WFP остаётся отдельной проверкой интерпретатора setup-python (не переносить в venv без доказательства совпадения реального процесса и firewall rule). Не утверждать, что всё сетевое взаимодействие или все пользовательские установки закрыты.

## Гигиена веток

`python tools/branch_hygiene.py` — read-only план (gh/Git, отдельный bare clone); `--apply --backup-dir NEW_DIRECTORY` включает нативное auto-delete и удаляет только точные merged PR heads, чьи merge commits входят в main. Неслитые закрытые PR требуют явного `--archive-closed PR:SHA`; сохраняется self-contained bundle всех remote heads, проверяются его refs и SHA-256, выполняется фактическое восстановление в отдельный bare clone с git fsck и точным сравнением refs, повторно проверяется API snapshot, atomic push с exact deletion leases. Open head/base, protected, неизвестные и изменившиеся refs не удаляются. Не запускайте одновременно с другими merge/созданием PR; GitHub PR state и Git ref deletion не единая транзакция. Локальные worktrees, теги и релизы не меняются. Запуск владельцем, не GitHub Actions с расширенными правами. Настройка auto-delete пока требует owner apply. Восстановление: git clone --bare PATH_TO_BUNDLE NEW_DIRECTORY; при необходимости push только выбранного ref после проверки.


## Измерение резидентной памяти RPC

~~~bash
python -m tools.benchmark_rpc_memory --samples 100 --repetitions 3
~~~

Стенд запускает отдельный дочерний Python-процесс для каждого режима, чередует порядок, проверяет синтетический GetAccounts и закрытие каждого канала, не удерживает коллекцию закрытых каналов. Контроль в отдельном процессе касается каждой страницы анонимного отображения 32 МиБ и требует прироста не менее 16 МиБ. Linux читает Rss из /proc/self/smaps_rollup, Windows — WorkingSetSize через GetProcessMemoryInfo. Снимки после старта сервера до прогрева, после прогрева, каждых 10 RPC, после сессии и остановки сервера; sampled_max — максимум этих снимков, не непрерывный peak. Метрика включает весь процесс (сервер, клиент, Python, разделяемые страницы), не только SDK. Сравнивать только сопоставимые запуски на одной ОС; нет порога выигрыша, доказательства утечки или её отсутствия, TLS или live. CI проверяет 3 повторения × 40 RPC на режим и пишет RPC_MEMORY_SMOKE. [Linux](https://man7.org/linux/man-pages/man5/proc_pid_smaps.5.html), [Windows](https://learn.microsoft.com/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo).


### Сверка независимых runners

Build reproducibility запускает две отдельные GitHub-hosted среды Linux и три Windows (каждая выполняет две сборки). Только JSON-отчёты хранятся 7 дней, не wheel. Compare independent runner reports требует ровно пять отчётов текущей попытки workflow, точные Git HEAD и SOURCE_DATE_EPOCH, SDK hash, builder, одинаковые Python 3.11 patch, архитектуру и семейство образа внутри ОС. Все wheel внутри каждой ОС должны совпасть по имени, размеру, entries и SHA-256. Linux требует одинаковой версии образа обоих runners; Windows требует минимум два runner с одинаковым полным окружением, третья реплика обязательна и может отличаться только версией образа. Отчёт содержит все среды, совпавшие replica IDs и image_version_drift; ни один отчёт не отбрасывается. Три разных образа, несовпадение wheel или неполный набор — FAIL. При повторном запуске нужны все пять отчётов одной попытки, поэтому запускайте workflow целиком. Это сверка хешей сборщиков; не повторное хеширование скачанных wheel, не независимая аттестация издателя и не равенство Windows/Linux. Дополнительная реплика повышает стоимость одного запуска, но уменьшает число повторов при rollout двух версий образа.


### Дополнительная проверка исходных коммитов

Stack запускает отдельный job только в каноническом публичном репозитории. tools/audit_source_advisories.py сверяет HEAD с GITHUB_SHA, SDK pin в locks/sdk-source.txt и pyproject.toml; отправляет только два SHA и публичный контроль mruby (OSV-2020-744, introduced commit) в [OSV querybatch](https://google.github.io/osv.dev/post-v1-querybatch/). Используется общий транспорт sca_lock с ограничением 1 МиБ, запретом redirect и timeout 30 с. Неполный ответ, pagination, отсутствие контроля и найденные advisory блокируют job. Пустой ответ по целевым SHA — PARTIAL, query_status NO_KNOWN_FINDINGS, coverage_verified false: индексирование проекта и соответствие установленным байтам этим не доказаны. Не изменяет pip-audit и не передаёт исходные файлы или токены. Не запускается в частных копиях проекта.


### Ограниченный RPC endurance

`python -m tools.benchmark_rpc_soak --samples 2000 --repetitions 2` переиспользует синтетический loopback GetAccounts, запускает отдельный процесс на режим/повтор, измеряет RSS и private resident (Linux) либо working set и private commit (Windows), число fd (включая временный fd перечисления) либо handles. Положительный контроль: 32 МиБ private allocation, 16 открытых и затем закрытых файлов. Снимки от прогрева до завершения и дополнительного ожидания 250 мс, без гарантии quiescence. Stack на обеих ОС Python 3.11 выполняет 2 повторения × 2 режима × 2000 RPC плюс прогрев. Это ограниченный по числу запросов эксперимент, не многочасовой soak, не непрерывный peak, не тест отсутствия утечек. Метрики включают сервер и интерпретатор; сравнение только внутри ОС. Нет новой зависимости или обращения к брокеру.


### Синтетическая TLS-проверка

`python -m pytest -q tests/test_transport_tls.py` использует установленный OpenSSL для временного CA и двух leaf-сертификатов (IP SAN 127.0.0.1 и 127.0.0.2). В CI отсутствие OpenSSL — FAIL, локально без OpenSSL три сетевых сценария пропускаются явно; проверка передачи штатного PEM остаётся. Реальный SDK create_channel вызывается с локальным target и подменённым только в тесте источником CA; сервер слушает loopback, имя не переопределяется, insecure channel запрещён, retry=1, токен синтетический. Доверенный CA + правильный SAN допускает один RPC; недоверенный CA и неправильный SAN отклоняются до обработчика. Проверка штатного PEM без сети подтверждает передачу байтов, не реальное доверие брокеру. OpenSSL — инструмент тестового окружения, не новая зависимость продукта; временные ключи не включаются в репозиторий. Начиная с 0.1.34 независимые egress-проверки включают эти четыре сценария через общий строгий runner; подготовка сертификатов отделена. TLS latency/live отдельно.


### Синтетическая производительность TLS RPC

`python -m tools.benchmark_rpc_tls --samples 200 --repetitions 2` переиспользует последовательный GetAccounts benchmark и реальную фабрику SDK с временным CA и loopback-only target. Для каждой ОС два повторения, два режима пула (default: параметр не задаётся; local: grpc.use_local_subchannel_pool=1), 200 измеряемых RPC per-call и 200 session плюс два прогрева на запуск. Порядок пулов меняется между повторами; порядок режимов чередуется внутри запуска. P50/P95/P99, CPU всего процесса, последовательная пропускная способность, точные счётчики вызовов и каналов. Сервер проверяет TLS и синтетический токен. Генерация сертификатов вне измерения; сохраняются прежние проверки без TLS. Измеряется время RPC, не время или число handshake/соединений, не WAN и не broker/live. Локальный pool — тестовая опция, не изменение транспорта продукта. Стенд не включён в существующий независимый egress-аудит.

## Кандидат SDK 1.51.0

Диагностический workflow `SDK source candidate audit` получает точный GitHub source ZIP и полный REST tree по заранее наблюдавшемуся SHA, сверяет множество и байты Git blobs, включая вложенный опубликованный wheel, затем повторно использует проверки RECORD, source/wheel и dependency contract. Не извлекает, импортирует, собирает или устанавливает SDK-кандидат. SHA-256 архива наблюдается, а не заранее подтверждён внешней аттестацией. Статус STATIC_OBSERVED означает завершение диагностики, не отсутствие расхождений, уязвимостей или одобрение перехода. Содержимое Git tree сверяется с полученным через TLS списком, не воспроизводится подпись publisher. SDK 1.51.0 добавляет requests и проверку версии по HTTPS при создании нового gRPC Client (check_sdk_version=True); необходимо подтвердить, что узкий адаптер не запускает этот путь. Pillow остаётся optional в исходниках. Для принятия требуется отдельная проверка полного графа зависимостей/хешей, SCA, матрица Python 3.11–3.14 Windows/Linux, egress и TLS, отсутствие регрессии. Публичный реестр 1.55.1 остаётся отдельным блокером.

Сравнение принимает ровно один LICENSE: прежний .dist-info/LICENSE либо .dist-info/licenses/LICENSE с Metadata-Version ≥2.4 и единственным License-File: LICENSE ([PEP 639](https://peps.python.org/pep-0639/)). Побайтовое совпадение с исходной лицензией остаётся обязательным для SOURCE_CONTENT_MATCH. Другие схемы не считаются автоматически проверенными.
