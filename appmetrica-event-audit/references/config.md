# Конфигурация аудита

```json
{
  "app_id": 123456,
  "industry": "games",
  "date_from": "2026-09-01",
  "date_to": "2026-09-07",
  "platforms": ["android", "ios"],
  "custom_event_mappings": {
    "ACHIEVED_LEVEL": ["level_up", "level_completed"]
  }
}
```

## Поля

- `app_id` — положительный числовой ID приложения AppMetrica.
- `industry` — один из `games`, `subscriptions`, `ecommerce`, `content_media`, `finance_telecom`, `delivery_booking`. Значение всегда выбирает пользователь.
- `date_from`, `date_to` — включительные даты в формате `YYYY-MM-DD` по времени на устройстве.
- `platforms` — непустой список из `android` и/или `ios`; это целевые платформы продукта.
- `custom_event_mappings` — необязательный явный маппинг канонического клиентского события на фактические имена. Каноническое имя проверяется вместе с перечисленными алиасами.

Не записывай OAuth-токен в конфигурацию. Скрипт читает его только из `APPMETRICA_OAUTH_TOKEN`.

