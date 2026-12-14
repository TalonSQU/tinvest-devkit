# Релиз 0.1.1

[Русский — оригинал](RELEASE_0_1_1.md) | [English](RELEASE_0_1_1.en.md)

**Дата:** 2026-11-03. **Версия:** 0.1.0 → 0.1.1. **Историческая готовность:** приёмка пакета, CI, CodeQL, защита репозитория и слияние PR №1 завершены. Публикация в реестре пакетов не входила в цель. PR [№1](https://github.com/TalonSQU/tinvest-devkit/pull/1) объединён с main на 427fb193f2e1dcfbad15d86a8c2881f94857a0a7. Аннотированный тег [v0.1.1](https://github.com/TalonSQU/tinvest-devkit/releases/tag/v0.1.1) указывает на 2c2d7d578b01fad964c92178eb6111ac103b8c85; GitHub Release опубликован согласно исходному отчёту.

## Изменения

- Канонический поиск UID, отказ от неоднозначного тикера, собственная модель Instrument и точный Decimal-шаг.
- Неизменяемая область чтения счёта, точное единственное совпадение ID, сверка ответов позиций и портфеля.
- Ограниченная курсорная пагинация, обнаружение повторов, ошибка вместо неполной истории.
- Совместимое расширение Python API без заявок, отмены, стратегии и live-исполнения.
- Инженерные границы, официальные ссылки и переносимые практики Rust; Rust-клиент не генерируется.
- Добавлен полный текст Apache-2.0, версия повышена до 0.1.1.
- SDK 1.49.3 сохранён, закреплён точный официальный upstream-коммит и SHA-256 архива после отказа TLS в hosted CI.
- Unit-тест scaffold использует --no-bootstrap; оркестрация bootstrap отдельно проверяется имитациями.

## Доказательства приёмки

- Python 3.11.15: 79 тестов прошли; 16 предупреждений SDK об устаревших FIGI-полях.
- Временный новый проект: все 8 команд bootstrap прошли, включая venv, установку SDK 1.49.3, devkit 0.1.1, pytest, пакета, тесты и compileall.
- 4 синтетических теста нового проекта: импорт, маршрутизация выбранного счёта, отказ при несовпадении ID, точное Decimal-преобразование.
- Doctor без токена вернул NOT READY и код 1 до запроса к брокеру.
- compileall, pip check, git diff --check прошли; wheel содержал клиент и лицензию.
- Временный каталог удалён после проверки; реальных токенов, запросов и данных не использовали.
- Повтор bootstrap из закреплённого GitHub-источника прошёл, 1 smoke-тест, pip check и compileall — PASS; doctor остановился на отсутствии credentials.

## GitHub Actions

| Проверка | Исторический результат |
|---|---|
| [CI №3](https://github.com/TalonSQU/tinvest-devkit/actions/runs/41532972996) | TLS реестра не прошёл на двух ОС; проверка TLS сохранена |
| [CI №4](https://github.com/TalonSQU/tinvest-devkit/actions/runs/41534573980) | PASS Ubuntu/Windows после фиксации официального архива; head 3b5f986e3fb174f29c5fb5189a235cfd61241f0c |
| [PR CI](https://github.com/TalonSQU/tinvest-devkit/actions/runs/41536406995), [CodeQL](https://github.com/TalonSQU/tinvest-devkit/actions/runs/41536406900) | PASS на e92cfca42c58d6910b15e2c55fcc3cc522221785 |
| [main CI](https://github.com/TalonSQU/tinvest-devkit/actions/runs/41538471982), [CodeQL](https://github.com/TalonSQU/tinvest-devkit/actions/runs/41538472114) | PASS на 427fb193f2e1dcfbad15d86a8c2881f94857a0a7 |

Dependabot настроен еженедельно. Ruleset Protect main требовал PR, Windows CI, Ubuntu CI и CodeQL; запрещал удаление защищённой ветки и non-fast-forward, без обхода.

## Границы

Нет реального брокерского подключения, sandbox, торговых операций и реальных данных в этой приёмке. Локальная среда Windows/Python 3.11.15, hosted Ubuntu/Windows; macOS не проверялся. Rust форматирование, Clippy, сборка и тесты неприменимы. Предупреждения FIGI сохранялись; SDK не повышен без проверки.

## Файлы релиза

pyproject.toml, LICENSE, src/tinvest_devkit/{client.py,mapper.py,models.py}, tests/{test_client.py,test_instruments.py,test_scaffold.py}, README.md, CHANGELOG.md, docs/{ARCHITECTURE.md,DEVELOPMENT.md,SECURITY.md,ENGINEERING_DECISIONS.md,RUST_ENGINEERING_GUIDE.md,TINVEST_API_BASELINE.md,RELEASE_0_1_1.md}.

## Git и публикация

PR №1 принят, main достиг 427fb193f2e1dcfbad15d86a8c2881f94857a0a7, pyproject.toml — 0.1.1. Ruleset и три проверки подтверждены до merge, CI/CodeQL прошли после него. Локальный main был синхронизирован fast-forward и чист на момент проверки. Тег и GitHub Release v0.1.1 относятся к 2c2d7d578b01fad964c92178eb6111ac103b8c85; реестр пакетов не входил в публикацию.
