# Доказательства релиза 0.2.0

[Русский — оригинал](RELEASE_0_2_0.md) | [English](RELEASE_0_2_0.en.md)

Опубликован 18.12.2026 10:41:45 UTC. Релиз исходников; wheel/sdist не приложены.

- [v0.2.0](https://github.com/TalonSQU/tinvest-devkit/releases/tag/v0.2.0): `9ba78658db7086d911132792477d3744b484a960`
- Кандидат: `a1911247a31a75bf677a7c357b6428114130f900`, 5/5 PASS.
- Main: 5/5 PASS: [50275774308](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774308), [50275774521](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774521), [50275774256](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774256), [50275774258](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774258), [50275774332](https://github.com/TalonSQU/tinvest-devkit/actions/runs/50275774332).
- Владелец подтвердил чистый main, расхождение 0/0 и RELEASE_0.2.0_PASS.
- Проверка wheel/sdist и импорт wheel в отдельном target прошли CI; независимая установка sdist в чистый venv не подтверждена. Synthetic loopback допустим; live-приёмки нет.

Универсальный инструментарий: read-only API, каталог инструментов, история и потоки рынка, долговременные наблюдения счетов, offline симуляция, явный sandbox, генерация проектов и контракт импортов. SDK остаётся 1.49.3 (исходный коммит `5b3bcca6af9d3a4e0bc347261ee6f6493acfe814`); #76 заблокирован. Без production исполнения, live-приёмки и гарантии полноты.
