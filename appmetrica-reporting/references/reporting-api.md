# AppMetrica Reporting API

Открывай этот референс при выборе незнакомых метрик и группировок, составлении фильтра или диагностике ошибки параметров.

## Официальные источники

- [Введение](https://appmetrica.yandex.ru/docs/en/mobile-api/stat/intro)
- [Авторизация](https://appmetrica.yandex.com/docs/en/mobile-api/intro/authorization)
- [Сегментация](https://appmetrica.yandex.ru/docs/en/mobile-api/stat/segmentation)
- [Таблица](https://appmetrica.yandex.com/docs/en/mobile-api/stat/ref/data)
- [Динамика](https://appmetrica.yandex.com/docs/en/mobile-api/stat/ref/bytime)
- [Drill down](https://appmetrica.yandex.com/docs/en/mobile-api/stat/ref/drilldown)

## Совместимость

Метрики и группировки используют семейства `ym:ge:`, `ym:ce:`, `ym:c:`, `ym:i:` и `ym:s:`. Разные семейства в одном запросе не смешиваются; фильтр может использовать другое семейство в предусмотренных API случаях.

Для `filters` всегда указывай `lang`: язык запроса влияет на значения фильтра. Ограничения фильтра: до 10 уникальных метрик и группировок, до 20 условий и до 2000 символов.

Для `bytime` параметр `group` задаёт временной шаг. В JSON метрики приходят как массивы значений по временным интервалам; `scripts/report.py` разворачивает их в длинный CSV.

Для `drilldown` строка содержит одну `dimension` текущего уровня и флаг `expand`; `parent_id` задаёт путь от корня.

Самый надёжный способ получить корректный набор параметров — настроить отчёт в интерфейсе AppMetrica и выбрать «Экспорт → Скопировать API-запрос таблицы/графика».
