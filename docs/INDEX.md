# Документация

[Русский — оригинал](INDEX.md) | [English](INDEX.en.md)

Русский — основной язык; английские файлы с суффиксом .en.md — синхронизированные переводы.

| Документ | Русский | English |
|---|---|---|
| Начало работы | [README](../README.md) | [README](../README.en.md) |
| История | [CHANGELOG](../CHANGELOG.md) | [CHANGELOG](../CHANGELOG.en.md) |
| Архитектура | [Архитектура](ARCHITECTURE.md) | [Architecture](ARCHITECTURE.en.md) |
| Разработка | [Разработка](DEVELOPMENT.md) | [Development](DEVELOPMENT.en.md) |
| Безопасность | [Безопасность](SECURITY.md) | [Security](SECURITY.en.md) |
| Диагностика | [Неполадки](TROUBLESHOOTING.md) | [Troubleshooting](TROUBLESHOOTING.en.md) |
| Решения | [Решения](ENGINEERING_DECISIONS.md) | [Decisions](ENGINEERING_DECISIONS.en.md) |
| Контракт API | [Снимок](TINVEST_API_BASELINE.md) | [Snapshot](TINVEST_API_BASELINE.en.md) |
| Rust | [Практики](RUST_ENGINEERING_GUIDE.md) | [Practices](RUST_ENGINEERING_GUIDE.en.md) |
| Релиз | [0.1.1](RELEASE_0_1_1.md) | [0.1.1](RELEASE_0_1_1.en.md) |
| Отчёт | [14.12.2026](DAILY_REPORT_2026-12-14.md) | [2026-12-14](DAILY_REPORT_2026-12-14.en.md) |

## Правила сопровождения

Изменяйте русский оригинал и английский перевод в одном PR. Сохраняйте смысл, версии, примеры, идентификаторы, команды, пути, ограничения и исторические доказательства. Ссылки на внутренние документы относительные, с переходом на соответствующий язык. Не переводите программные идентификаторы, схемы, настройки и CLI-контракты. Оригинальный [LICENSE](../LICENSE) Apache-2.0 остаётся юридическим текстом на английском; его описание на русском и английском доступно в README.

Проверяйте обе версии при изменении публичного поведения; не утверждайте полноту перевода только по наличию файла. Локальные команды и выводы сохраняют фактические англоязычные сообщения. Исторический отчёт фиксирует состояние на указанную дату; не переписывайте доказательства при обновлении.

Рекомендации GitHub: [README и относительные ссылки](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes).
