# Configuration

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
      "name": "Opened catalog",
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
      "name": "Added to cart",
      "any_of": [{"event": "add_to_cart"}]
    }
  ]
}
```

## Fields

- `metric`: `users` or `devices`.
- `timezone`: the AppMetrica report's IANA time zone, such as `Europe/Moscow`. It must match the local time used in the Logs API `event_datetime` fields.
- `session_scope`: `one` or `any`.
- `allow_intermediate_events`: whether to count the next step if other events occurred between steps.
- `window_seconds`: a positive integer defining a single funnel-wide window starting at the first step, or `null` for no additional time limit.
- `segment_filter`: a Reporting API filter expression or an empty string.
- `steps`: 2 to 10 steps.
- `any_of`: a nonempty list of alternative events for the step, combined with OR.
- `source`: `event` by default, `session_start` for app launches, or `ecommerce` for E-commerce actions. Use event `start` for a launch and `purchase` for a purchase.
- `params`: all conditions within one event are combined with AND.

Parameter operators: `eq`, `neq`, `contains`, `exists`, `in`, `gt`, `gte`, `lt`, `lte`.
