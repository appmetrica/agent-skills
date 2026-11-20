# Матрица ролей и метрик

Используй префиксы публичного Reporting API из таблиц ниже. Перед расширением набора проверяй метаданные API. Каждый namespace запрашивай отдельно.

## Продукт и аналитика

Обязательные блоки:

| Блок | Namespace | Метрики публичного API | Интерпретация |
|---|---|---|---|
| Аудитория | `ym:u:` | `ym:u:activeUsers`, `ym:u:newUsers`, `ym:u:newUsersShare` | Рост active/new users положителен; падение требует разреза по платформе, версии или источнику |
| Сессии | `ym:s:` | `ym:s:sessions`, `ym:s:sessionsPerUser`, `ym:s:totalSessionDurationPerUser` | Снижение частоты и времени без падения аудитории может быть продуктовым сигналом |
| Retention | нативный cohort tool | `appmetrica_retention_data` | Покажи размер когорты и долю вернувшихся; сравни сопоставимые по зрелости когорты |

События `ym:ce2:` подключай, только если известны ключевые события приложения или метаданные подтверждают корректные метрики. Не выбирай случайное событие за пользователя.

## Маркетинг

| Блок | Namespace | Метрики публичного API | Интерпретация |
|---|---|---|---|
| Привлечение | `ym:ts:` | `ym:ts:advInstallDevices`, `ym:ts:userClicks`, `ym:ts:clickToInstallConversion`, `ym:ts:impressions`, `ym:ts:impressionToInstallConversion`, `ym:ts:reengagedDevices` | Сопоставь объём и конверсию; рост установок при падении конверсии требует разреза по источнику |
| Атрибутированные конверсии | `ym:ae2:` | `ym:ae2:attributedEvents`, `ym:ae2:attributedDevices`, `ym:ae2:attributedSessions` | Используй только после подтверждения метаданных; при отказе API явно отметь непокрытый блок |

Для диагностики заметного изменения повтори запрос с релевантным разрезом: источник, кампания, платформа или страна. Не смешивай разрезы разных namespaces.

## Монетизация

Подставь код валюты вместо `CURRENCY`, например `RUB` или `USD`.

| Блок | Namespace | Метрики публичного API | Интерпретация |
|---|---|---|---|
| Выручка | `ym:r2:` | `ym:r2:revenue<CURRENCY>`, `ym:r2:revenuePerDevice<CURRENCY>` | Разделяй изменение масштаба аудитории и монетизации на устройство |
| In-app | `ym:r2:` | `ym:r2:inappRevenue<CURRENCY>`, `ym:r2:inappRevenuePerDevice<CURRENCY>`, `ym:r2:inappRevenuePerPayingDevice<CURRENCY>` | Рост total при падении per-paying-device может означать изменение структуры плательщиков, но не называй причиной без разреза |
| Ads | `ym:r2:` | `ym:r2:adRevenue<CURRENCY>`, `ym:r2:adRevenuePerDevice<CURRENCY>` | Сравни total и per-device |

`yan:m:` — namespace Boost; публичным AppMetrica Reporting API не подменять.

## Разработка и QA

| Блок | Namespace | Метрики публичного API | Интерпретация |
|---|---|---|---|
| Crashes | `ym:cr2:` | `ym:cr2:crashes`, `ym:cr2:crashSessions`, `ym:cr2:crashesFreeSessionsPercentage`, `ym:cr2:crashesFreeDevicesPercentage` | Рост crashes и crash sessions отрицателен; рост crash-free percentages положителен |

Errors (`ym:er2:`), ANR (`ym:anr2:`) и technology (`ym:t:`) добавляй через нативный инструмент или после проверки метаданных. Если доступен разрез по версии приложения/ОС/устройству, используй его для главного ухудшения.

## Порог и статус

- 🟢 — улучшение или стабильность в допустимом диапазоне.
- 🟡 — изменение от 10% по модулю без достаточных данных о влиянии либо неполное покрытие.
- 🔴 — подтверждённое ухудшение ключевой метрики не менее чем на 10% или существенная потеря покрытия данных.

Порог — эвристика, не продуктовый SLA. Если у пользователя есть собственные пороги, они приоритетнее.
