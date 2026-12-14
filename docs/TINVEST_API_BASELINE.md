# Снимок контракта API Т-Инвестиций

[Русский — оригинал](TINVEST_API_BASELINE.md) | [English](TINVEST_API_BASELINE.en.md)

**Проверено:** 2026-11-03 по официальному порталу Т-Банка и репозиторию контрактов Tinkoff/investAPI. Это датированный снимок, а не сгенерированный контракт. Перед обновлением перепроверьте источники.

## Протоколы и SDK

- API предоставляет gRPC, REST-прокси, gRPC-web и WebSocket. Devkit использует одиночные gRPC-вызовы через официальный Python SDK; потоки не реализованы.
- Python-пакет t-tech-investments 1.49.3. После недоступности реестра пакетов Т-Банк объявил временный перенос в Invest-SDK; закреплены точный коммит и SHA-256 архива. Перед сменой источника перепроверьте официальный канал.
- В проверенном перечне языков нет поддерживаемого Rust SDK, репозиторий указывает общественные реализации. Devkit не заявляет Rust API.
- Не копируйте вручную сгенерированные SDK-типы из protobuf-схемы в прикладной код.
- Типы токена: read-only, полный доступ и sandbox. Используйте read-only токен; devkit остаётся только для чтения.

## Используемые методы

| Метод | Существенный контракт |
|---|---|
| UsersService/GetAccounts | ID счетов; первый счёт не выбирается неявно |
| OperationsService/GetPositions / GetPortfolio | Требуется ID; отдельный запрос для каждого счёта |
| OperationsService/GetOperationsByCursor | ID обязателен; limit по умолчанию 100, максимум 1000; has_next/next_cursor; devkit ограничивает количество страниц |
| InstrumentsService/GetInstrumentBy / FindInstrument | Канонический UID; GetInstrumentBy поддерживает UID, FIGI, тикер + class_code; точное совпадение тикера, неоднозначность; лот, валюта, минимальный шаг цены, доступность торговли через API |
| MarketDataService/GetCandles | UTC from/to; instrument ID: UID, FIGI или тикер + class_code; лимиты окна и числа результатов зависят от интервала |

## Дедлайны, повторы, лимиты

Официальные рекомендации: GetPortfolio 1500 мс, GetPositions 1000 мс, GetCandles 500 мс. Публичные сигнатуры используемых методов Python SDK не предоставляют аргумент timeout на вызов; devkit не заявляет соблюдение этих дедлайнов. Нужен отдельный дизайн SDK/interceptor с тестами. UNAVAILABLE означает недоступность сервиса, RESOURCE_EXHAUSTED включает лимиты; автоматически повторяется только ограниченный UNAVAILABLE. Чтение не оправдывает всплески запросов.

## Официальные источники
- [Протоколы и endpoints](https://developer.tbank.ru/invest/intro/developer/protocols/)
- [Типы токенов и авторизация](https://developer.tbank.ru/invest/intro/intro/token)
- [Распространение SDK](https://developer.tbank.ru/invest/release/new_sdk_repo)
- [Официальные protobuf-контракты](https://github.com/Tinkoff/investAPI/tree/main/src/docs/contracts)
- [Контракт GetAccounts](https://developer.tbank.ru/invest/api/users-service-get-accounts)
- [Счета и изоляция](https://developer.tbank.ru/invest/services/accounts/users)
- [Метаданные GetInstrumentBy](https://developer.tbank.ru/invest/api/instruments-service-get-instrument-by)
- [Контракт FindInstrument](https://developer.tbank.ru/invest/api/instruments-service-find-instrument)
- [Идентификаторы инструмента](https://developer.tbank.ru/invest/intro/intro/faq_identification)
- [Методы позиций и портфеля](https://developer.tbank.ru/invest/services/operations/methods)
- [Контракт и пагинация операций](https://developer.tbank.ru/invest/api/operations-service-get-operations-by-cursor)
- [Контракт и лимиты свечей](https://developer.tbank.ru/invest/api/market-data-service-get-candles)
- [Исторические свечи](https://developer.tbank.ru/invest/intro/intro/load_history)
- [Рекомендуемые дедлайны](https://developer.tbank.ru/invest/intro/developer/deadlines)
- [Лимиты API](https://developer.tbank.ru/invest/intro/intro/limits)
- [Коды ошибок gRPC](https://developer.tbank.ru/invest/intro/developer/error-codes/errors)

