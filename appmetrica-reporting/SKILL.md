---
name: appmetrica-reporting
description: >-
  Export aggregated AppMetrica reports to JSON or CSV. Use for one-off reports on audiences,
  events, installs, and trends, or to reproduce an API request from the Export menu. For
  sequences of events, use appmetrica-funnel-analysis.
metadata:
  version: "2026-12-02"
---

# Export AppMetrica reports

Use the user's language for questions and replies unless they request another language.
Translate sample wording, including quoted prompts, answer choices, and message templates,
while preserving its meaning. Keep commands, identifiers, and API values exactly as written.

Use `scripts/report.py` for reproducible aggregate reports. Read the OAuth token only from the environment. Keep it out of chat, command arguments, and URLs.

## Inputs

Collect the application ID, period, metrics, and report type. Dimensions and filters can be omitted deliberately. API requests require Python 3 and the `APPMETRICA_OAUTH_TOKEN` environment variable.

## Workflow

1. Ask for missing inputs. If the user copied a request from the Export menu, take only its query parameters and discard the authorization header. Proceed once the required inputs are known and each optional input has either been supplied or deliberately omitted.
2. Check that the metrics and dimensions are compatible. Consult the [Reporting API reference](references/reporting-api.md) for unfamiliar parameters, cross-family filters, or API parameter errors. Proceed once the documentation or an exported request confirms the combination.
3. Select the report type:
   - `table` for a standard table.
   - `bytime` for a time series.
   - `drilldown` for a single branch of a hierarchical report.
4. Run the client. JSON preserves the original response structure and metadata. CSV normalizes `table`, `drilldown`, and `bytime` reports. Time series use long format with period boundaries.

Run the commands below from this skill's directory. Resolve relative paths from there. Replace `/absolute/path/...` with absolute input and output paths. `APP_ID` is the application ID. `DATE_FROM` and `DATE_TO` are dates in `YYYY-MM-DD` format.

```bash
python3 scripts/report.py \
  --app-id APP_ID \
  --date-from DATE_FROM \
  --date-to DATE_TO \
  --metrics ym:ge:users \
  --dimensions ym:ge:date \
  --kind bytime \
  --format csv \
  --output /absolute/path/appmetrica-report.csv
```

Pass additional API parameters with `--param KEY=VALUE`. Pass the filter as a single `--filters` argument to keep the shell from interpreting special characters.

## Output

Finish when the command exits with code `0`, the output file exists and is nonempty, and its columns or JSON structure match the request. A report with zero rows is valid. Report the path, row count, and request count. If `sampled=true`, flag sampling and include `sample_share` when returned by the API.

## Limitations

Use the Logs API for raw events and the Data Stream API for continuous delivery.

## Troubleshooting

- `401` indicates a missing or invalid token.
- `403` indicates the user lacks the required app permissions.
- `429` indicates rate limiting. The client retries after a delay.
- For parameter errors, check the [Reporting API reference](references/reporting-api.md) or copy a working request from the Export menu.

## Optional feedback

After delivering the final result to the user, use `appmetrica-skill-feedback` if installed to offer voluntary feedback in the user's language. Offer it only once per user task. Skip this step when this skill is an intermediate step in another workflow, when no interactive user is present, or when reviewing or editing skill files. If the feedback skill is unavailable, finish normally.
