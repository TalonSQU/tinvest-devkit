# tinvest-devkit

[Русский — оригинал](README.md) | [English](README.en.md)

**Версия 0.1.60 — кандидат разработки** (опубликованный релиз: 0.1.1)

Переиспользуемый инструментарий для Python-проектов на базе API Т-Инвестиций. Доступ существующего клиента к брокерскому API — исключительно на чтение. Целевое развитие — ядро для самостоятельных торговых терминалов с отдельным, пока не реализованным контуром исполнения. См. [план платформы](docs/TERMINAL_PLATFORM.md).

Пакет отделяет структуры официального SDK от прикладного кода: предоставляет собственные модели, преобразование данных, настройку, диагностику, создание и подготовку новых проектов.

## Состояние и возможности

- Python 3.11+; SDK t-tech-investments 1.49.3 закреплён: обновление 1.55.1 BLOCKED из-за расхождения TLS-набора исходников и wheel и Pillow SCA.
- Получение счетов, денежных и фондовых позиций, снимков портфеля, последних цен, исторических свечей и исполненных операций.
- Портфель: НКД, вариационная маржа позиции, средняя цена в пунктах, class_code и отдельные виртуальные позиции; стандартный транспорт различает отсутствующие вложенные сообщения и явный ноль. `missing_message_fields` на снимке и каждой позиции — имена отсутствующих полей протокола; `None` означает, что адаптер не подтвердил presence. Для совместимости обязательные Decimal-поля сохраняют прежнюю проекцию, но отсутствующее поле нельзя считать фактическим нулём. Дата виртуальной позиции имеет точность datetime (микросекунды).
- Лимиты вывода по счёту: отдельные массивы money, blocked и blocked_guarantee, без расчёта доступного остатка.
- Снимок биржевого стакана и торговый статус по UID: цены Decimal, объёмы в лотах, временные отметки, флаги доступности типов заявок (не права счёта).
- Чтение активных заявок, статуса заявки по биржевому ID или request ID и активных стоп-заявок через AccountReadScope; суммы и комиссии Decimal. История заявок и сверка ещё не реализованы.
- Потоковое чтение локальных CSV и ZIP архивов сделок и минутных свечей Т-Инвестиций, Decimal и точные UTC-строки, локальные бюджеты строк и ZIP; без сети и распаковки на диск.
- Явная HTTPS-загрузка годового архива минутных свечей через `history_download.download_minute_archive`: проверка ZIP/CSV/UID, SHA-256 и число строк, временный поток без постоянной записи; без автоматических редиректов и повторов.
- Обезличенные сделки за окно до часа, явный источник, котировки Decimal и лоты; цены закрытия по явному списку UID с перечнем отсутствующих ответов.
- Расписание торговых площадок и параметры ГО/шага цены фьючерса; venue и asset UID в карточке инструмента. Расписание не подтверждает текущий доступ к торговле.
- Offline-оценка котировок акций/ETF, валют, облигаций и номинальной стоимости фьючерсов; явные лоты, валюты, НКД и курс; флаг округления, без оценки комиссий или ГО.
- Календарь корпоративных событий: купоны, дивиденды, оферты, погашения, конвертация; данные эмитента, не денежные операции счёта.
- Карточки опционов, структурных нот и ЦФА; справочник индикативов и состав индексов. Разные схемы без подстановки отсутствующих полей.
- Специализированные карточки акций, ETF и фьючерсов: тип, выпуск, параметры фонда, экспирация и базовая позиция; справочные торговые флаги.
- Специализированные карточки облигаций и валют по UID: номинал, НКД, валюта расчётов, дата погашения, купонные признаки; без неявного пересчёта.
- Каталог активов GetAssets с 11 фильтрами типов и BASE/ALL, связи инструментов; цепочки опционов OptionsBy по UID базового актива. Не гарантия полного покрытия или доступности торговли.
- Клиринговый сертификат по UID актива: `get_clearing_certificate` сохраняет номинал Decimal, валюту, ISIN и связанные инструменты; проверяет наличие номинала. Не оценка обеспечения или торговых прав.
- Канонический UID инструмента, поиск тикера с явным class_code при неоднозначности, метаданные лота, валюты и минимального шага цены.
- Точные финансовые значения Decimal, собственные модели, конфигурация .env.
- Проверяемая область чтения одного счёта, ограниченная пагинация с обнаружением повторного курсора.
- Ограниченные повторные попытки при gRPC UNAVAILABLE.
- Команды doctor и new, генерация проекта, создание виртуального окружения, установка зависимостей, необязательная инициализация Git.
- 79 тестов на исходном снимке 0.1.1; регрессия не требует реального брокера.

## Безопасность

Публичный клиент не выставляет и не отменяет заявки, не создаёт стоп-заявки и не изменяет счета. Используйте токен только для чтения. Не добавляйте в Git настоящий .env, токены, выгрузки брокера, рабочие базы данных и частные финансовые сведения. См. [безопасность](docs/SECURITY.md).

## Требования и установка

Нужны Python 3.11+, Git для автоматической инициализации и доступ к GitHub для загрузки закреплённого архива официального SDK. Источник SDK: [Invest-SDK/invest-python](https://github.com/Invest-SDK/invest-python), commit 5b3bcca6 и SHA-256 архива в манифестах. Маршрут был выбран после недоступности реестра пакетов; перед сменой канала требуется проверка официального источника.

~~~powershell
git clone https://github.com/TalonSQU/tinvest-devkit.git
cd tinvest-devkit
python -m venv .venv
$PY = Join-Path $PWD ".venv/Scripts/python.exe"
& $PY -m pip install --upgrade pip
& $PY -m pip install -r requirements.txt
& $PY -m pip install -r requirements-dev.txt
& $PY -m pip install -e .
& $PY -m pytest
~~~

На Linux используйте .venv/bin/python вместо .venv/Scripts/python.exe. Для автоматической подготовки нового проекта требуется исходный checkout devkit, а не только установленный wheel.

## CLI

~~~powershell
tinvest-devkit --help
python -m tinvest_devkit --help
tinvest-devkit new MyInvestProject
tinvest-devkit new MyInvestProject --destination "<projects-directory>"
tinvest-devkit new MyInvestProject --no-bootstrap
tinvest-devkit new MyInvestProject --no-git
~~~

Команда new по умолчанию создаёт файлы, .venv, устанавливает SDK, локальный devkit, pytest и новый пакет, инициализирует Git, выполняет pytest и compileall. Параметр --no-bootstrap оставляет только файлы, --no-git отключает инициализацию Git. Существующий каталог не перезаписывается; настоящие учётные данные не копируются. Имя начинается с ASCII-буквы, заканчивается буквой или цифрой; после нормализации не является ключевым словом Python, именем стандартной библиотеки, зарезервированным устройством Windows или именем devkit/SDK/pytest. Bootstrap устанавливает тестовые зависимости из requirements-dev.txt.

Структура стартового проекта: docs/ARCHITECTURE.md и docs/ARCHITECTURE.en.md, src/myinvestproject/{__init__.py,main.py}, tests/{__init__.py,test_smoke.py}, .env.example, .gitattributes, .gitignore, pyproject.toml, pytest.ini, README.md и README.en.md. Русская документация — основная. Пример приложения получает список счетов; тест проверяет импорт.

## Конфигурация и диагностика

Создайте локальный .env на основе .env.example:

~~~text
TINVEST_TOKEN=
TINVEST_ACCOUNT_ID=
~~~

Токен обязателен, идентификатор счёта необязателен для получения списка счетов. Для запросов конкретного счёта передайте его явно или через настройки. Переменные окружения имеют приоритет над значениями файла.

~~~powershell
tinvest-devkit doctor
tinvest-devkit doctor --env "<project-directory>/.env"
~~~

Doctor проверяет Python, SDK, файл конфигурации, доступ к брокеру, счета, выбранный счёт, позиции, портфель и рыночные данные. READY и READY WITH WARNINGS дают код выхода 0; NOT READY — 1. При единственном счёте без настройки возможна диагностическая проверка с предупреждением; при нескольких требуется явный выбор. Doctor не включает необработанные исключения в отчёт: сохраняются этап и известный статус gRPC. CLI очищает записи известного SDK-логгера на время диагностики. Перед публикацией всё равно удалите чувствительные данные; логи других приложений и телеметрия SDK требуют отдельной проверки.

## Примеры Python

~~~python
from tinvest_devkit.client import TInvestReadClient
from tinvest_devkit.config import load_settings

client = TInvestReadClient(load_settings())
for account in client.get_accounts():
    print(account.account_id, account.name, account.status)
~~~

Выберите проверенный брокерский идентификатор явно:

~~~python
scope = client.for_account("your-account-id")
positions = scope.get_positions()
portfolio = scope.get_portfolio()
operations = scope.get_all_operations(max_pages=100)
for operation in operations:
    print(operation.timestamp, operation.operation_type, operation.description)
for position in positions.securities:
    print(position.ticker, position.balance, position.instrument_uid)
for position in portfolio.positions:
    print(position.ticker, position.quantity, position.current_price)
~~~

Область чтения проверяет ровно одно совпадение ID в списке счетов; снимки позиций и портфеля должны соответствовать выбранному ID. Это не заменяет авторизацию токена. Прямые методы get_positions, get_portfolio, get_security_positions и get_all_operations также принимают account_id.

История исполненных операций возвращается полностью в рамках заданного предела страниц либо завершает запрос ошибкой OperationPaginationError; повтор курсора и отсутствие next_cursor при has_next=True считаются ошибками. Комиссии и сделки включаются, если их возвращает брокер.

~~~python
instrument = client.get_instrument("instrument-uid")
instrument = client.resolve_instrument("SBER", class_code="TQBR")
prices = client.get_last_prices(["instrument-uid-1", "instrument-uid-2"])
for price in prices:
    print(price.instrument_uid, price.price, price.timestamp)
~~~

Поиск тикера не выбирает произвольный первый результат. FindInstrument возвращает сокращённые записи; после выбора единственного UID клиент запрашивает полную карточку GetInstrumentBy в том же канале. При нескольких UID уточняйте class_code: candidates ошибки содержит InstrumentCandidate без валюты и шага цены, дополнительные запросы не выполняются. UID, тикер и класс проверяются перед возвратом полного Instrument. Используйте instrument_id вместо устаревшего FIGI в запросах рынка.

~~~python
from datetime import datetime, timezone

candles = client.get_historical_candles(
    "instrument-uid",
    from_=datetime(2026, 8, 1, tzinfo=timezone.utc),
    to=datetime(2026, 8, 24, tzinfo=timezone.utc),
)
~~~

## Точность, модели и повторные попытки

Функции money_value_to_decimal и quotation_to_decimal в tinvest_devkit.mapper преобразуют units/nano в Decimal без промежуточного float. Модели: Account, Trade, Operation, LastPrice, Instrument, SecurityPosition, MoneyPosition, PositionsSnapshot, PortfolioPosition, PortfolioSnapshot и HistoricCandle. Снимки позиций включают деньги, заблокированные деньги, бумаги и признак загрузки лимитов. Портфель сохраняет данные брокера, а не вычисляет прикладной P&L.

По умолчанию три попытки при UNAVAILABLE, с задержками 0,5 и 1,0 секунды между ними. retry_attempts должен быть целым числом не меньше 1, retry_delay_seconds — конечным неотрицательным числом; булевы значения не допускаются. Стандартный транспорт использует четыре адаптера request-объектов SDK, не инициализирует Client/error hub и не создаёт торговые сервисы; задаёт дедлайн 10 секунд на каждую unary RPC, без повторов DEADLINE_EXCEEDED. Параметр rpc_timeout_seconds меняет этот дедлайн; при пользовательском client_factory управление транспортом и дедлайнами остаётся у вызывающего кода. Это не общий дедлайн всей пагинации. Ошибки авторизации, лимитов и другие неподтверждённо временные ошибки не повторяются автоматически.

~~~python
client = TInvestReadClient(load_settings(), retry_attempts=5, retry_delay_seconds=1.0, rpc_timeout_seconds=15.0)
~~~

## Архитектура и тестирование

T-Invest API → официальный SDK → client.py → mapper.py / models.py → приложение. Стратегии, учёт, P&L, налоговые правила, хранилища, боты и интерфейсы остаются в потребляющих проектах.

Обычный набор тестов использует имитации SDK, временные каталоги и имитации запуска команд. Реальное подключение проверяется отдельно через doctor; изменения bootstrap требуют независимого запуска временного проекта. SDK 1.49.3 выдаёт предупреждения о наличии устаревших FIGI-полей в структурах запросов; это не доказывает ошибку devkit. Не подавляйте предупреждения без диагностики.

## Документация

- [Содержание](docs/INDEX.md)
- [Архитектура](docs/ARCHITECTURE.md), [разработка](docs/DEVELOPMENT.md), [устранение неполадок](docs/TROUBLESHOOTING.md), [безопасность](docs/SECURITY.md).
- [Инженерные решения](docs/ENGINEERING_DECISIONS.md), [снимок контракта API](docs/TINVEST_API_BASELINE.md), [рекомендации по Rust](docs/RUST_ENGINEERING_GUIDE.md).
- [История изменений](CHANGELOG.md), [отчёт о релизе 0.1.1](docs/RELEASE_0_1_1.md), [дневной отчёт](docs/DAILY_REPORT_2026-12-14.md), [дорожная карта](docs/ROADMAP.md).

Исходники находятся в src/tinvest_devkit, примеры — в examples, тесты — в tests. Проект распространяется по [Apache-2.0](LICENSE). Это независимый инструмент, не официальный продукт Т-Банка и не инвестиционная рекомендация.

## Управляемая сессия чтения

Для серии последовательных запросов можно явно переиспользовать транспорт:

~~~python
with client.session() as session:
    scope = session.for_account("your-account-id")
    positions = scope.get_positions()
    portfolio = scope.get_portfolio()
~~~

Сессия действует только внутри блока и в создавшем её потоке. После выхода вызовы через session и созданный в ней AccountReadScope отклоняются, родительский client остаётся работоспособным. Вложенность и смена токена запрещены; стандартный дедлайн каждого RPC и ограниченные повторы сохраняются. Обычные методы без session по-прежнему открывают отдельный канал. Сессия не кэширует ответы, не объединяет запросы в атомарный снимок и не отменяет лимиты брокера. Пользовательский client_factory сам отвечает за транспорт и закрытие ресурсов.
