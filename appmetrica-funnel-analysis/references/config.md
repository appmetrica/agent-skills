# Конфигурация

```json
{
  "app_id": 123456,
  "date_from": "2026-09-01",
  "date_to": "2026-09-07",
  "timezone": "Europe/Moscow",
  "metric": "users",
  "session_scope": "any",
  "allow_intermediate_events": true,
  "window_seconds": null,
  "segment_filter": "",
  "steps": [
    {
      "name": "Открыл каталог",
      "any_of": [
        {"source": "event", "event": "catalog_open"},
        {
          "event": "screen_view",
          "params": [
            {"path": "screen.name", "op": "eq", "value": "catalog"}
          ]
        }
      ]
    },
    {
      "name": "Добавил в корзину",
      "any_of": [{"event": "add_to_cart"}]
    }
  ]
}
```

## Поля

- `metric`: `users` или `devices`.
- `timezone`: IANA-таймзона отчёта AppMetrica, например `Europe/Moscow`; она должна совпадать с локальным временем полей `event_datetime` Logs API.
- `session_scope`: `one` или `any`.
- `allow_intermediate_events`: учитывать ли следующий шаг, если между шагами были другие события.
- `window_seconds`: положительное целое для одного окна от первого шага на всю воронку или `null`, если дополнительного ограничения нет.
- `segment_filter`: выражение фильтра Reporting API или пустая строка.
- `steps`: от 2 до 10 шагов.
- `any_of`: непустой список событий шага, объединённых OR.
- `source`: `event` по умолчанию, `session_start` для запуска приложения или `ecommerce` для E-commerce-действий. Для старта используй событие `start`, для покупки — `purchase`.
- `params`: все условия внутри одного события объединяются AND.

Операторы параметров: `eq`, `neq`, `contains`, `exists`, `in`, `gt`, `gte`, `lt`, `lte`.
