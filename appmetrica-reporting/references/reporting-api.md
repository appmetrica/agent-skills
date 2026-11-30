# AppMetrica Reporting API

Consult this reference when selecting unfamiliar metrics or dimensions, building a filter, or diagnosing a parameter error.

## Official sources

- [Introduction](https://appmetrica.yandex.ru/docs/en/mobile-api/stat/intro)
- [Authorization](https://appmetrica.yandex.com/docs/en/mobile-api/intro/authorization)
- [Segmentation](https://appmetrica.yandex.ru/docs/en/mobile-api/stat/segmentation)
- [Table](https://appmetrica.yandex.com/docs/en/mobile-api/stat/ref/data)
- [Time series](https://appmetrica.yandex.com/docs/en/mobile-api/stat/ref/bytime)
- [Drill down](https://appmetrica.yandex.com/docs/en/mobile-api/stat/ref/drilldown)

## Compatibility

Metrics and dimensions belong to families such as `ym:ge:`, `ym:ce:`, `ym:c:`, `ym:i:`, and `ym:s:`. Keep them within one family per request. Filters may use a different family in cases supported by the API.

Always specify `lang` with `filters` because the query language affects filter values. A filter supports up to 10 unique metrics and dimensions, 20 conditions, and 2000 characters.

For `bytime`, `group` sets the time interval. JSON returns each metric as an array of values across intervals. `scripts/report.py` expands these into long-format CSV.

For `drilldown`, each row contains one `dimension` for the current level and an `expand` flag. `parent_id` specifies the path from the root.

The most reliable way to obtain valid parameters is to configure the report in the AppMetrica UI, then use the Export menu to copy the table or chart API request.
