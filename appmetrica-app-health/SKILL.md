---
name: appmetrica-app-health
description: >-
  Summarize app health in AppMetrica for the user's role by comparing two consecutive periods.
  Use for questions such as “How is the app doing?” or “What changed?” and for regular health checks.
  For an ad hoc data export, use appmetrica-reporting.
metadata:
  version: "2026-12-02"
---

# App health summary in AppMetrica

Use the user's language for questions and replies unless they request another language.
Translate sample wording, including quoted prompts, answer choices, and message templates,
while preserving its meaning. Keep commands, identifiers, and API values exactly as written.

Prepare a personalized summary. Select data for the user's role, fetch it immediately, compare two consecutive periods, and support your conclusions with data. Go beyond listing available reports.

See the [role matrix](references/role-matrix.md) for metric sets and their interpretation.

## Inputs

The scripts require Python 3. Public API requests require the [appmetrica-reporting](../appmetrica-reporting/SKILL.md) skill installed alongside this directory and the `APPMETRICA_OAUTH_TOKEN` environment variable. Keep the token out of commands, output, and artifacts.

Collect the following inputs:

1. The application's `app_id`.
2. The user's role: `product`, `marketing`, `monetization`, or `developer`.
3. The period. By default, compare the last 7 complete calendar days with the preceding 7 days. Exclude the current incomplete day.
4. For monetization, the currency.

Ask for missing inputs one at a time, waiting for each answer:

1. Start with the app. “Which `app_id` should I check?”
2. Then ask about the role. “Which perspective should I use: product/analytics, marketing, monetization, or development/QA?”
3. Then ask about the period. “Should I compare the last 7 complete days with the previous 7, or use a different period?”
4. For monetization only, if the currency is still unknown, ask “Which currency should I use?”

Never combine two questions in one message. Even when the default period would work, offer it in a separate question first. Skip questions the user has explicitly answered.

## Workflow

Run all commands below from this skill's directory. Resolve relative paths from there. Replace `/absolute/path/...` with absolute paths to the inputs and outputs. The reporting script, `../appmetrica-reporting/scripts/report.py`, is in the sibling skill.

### 1. Establish the scope

State the application, role, and both comparison periods. Select reports based on the role without asking the user to choose them.

### 2. Prepare requests

Read the relevant section of the [role matrix](references/role-matrix.md).

- Use one namespace per request. Never mix metrics with different prefixes.
- Never invent metric names. Check metrics against native AppMetrica metadata first when available.
- Without native metadata, use only metrics listed in the matrix. Treat an API rejection as missing coverage, never as a zero value.
- Prefer the native tools `appmetrica_user_info`, `appmetrica_namespace_data`, `appmetrica_retention_data`, and `appmetrica_insight_data` when available. Fetch the user context first, then query each namespace in turn, followed by retention and insights.
- Otherwise, use the sibling `appmetrica-reporting` skill and run `../appmetrica-reporting/scripts/report.py` separately for the current and previous periods.

This public API example uses no dimensions. Replace `APP_ID` with the application ID and `DATE_FROM` and `DATE_TO` with dates in `YYYY-MM-DD` format. Repeat for the previous period using a separate output file.

```bash
python3 ../appmetrica-reporting/scripts/report.py \
  --app-id APP_ID \
  --date-from DATE_FROM \
  --date-to DATE_TO \
  --metrics 'ym:u:activeUsers,ym:u:newUsers' \
  --output /absolute/path/appmetrica-current.json
```

### 3. Compare periods

Compare the totals for the same set of metrics across both exports:

```bash
python3 scripts/compare_periods.py \
  --current /absolute/path/appmetrica-current.json \
  --previous /absolute/path/appmetrica-previous.json
```

Calculate relative change as `(current - previous) / abs(previous) * 100`.

- When `previous = 0` and `current > 0`, mark the metric as `new`. Do not report an infinite percentage.
- Mark missing data as `no_data`. Never substitute zero.
- For shares and percentages, also show the change in percentage points.
- Account for direction. Growth in users, retention, and revenue is usually positive. Increases in crashes, errors, and ANRs are negative.
- By default, flag changes of at least 10% in either direction. Always show the role's key metrics, even when stable.

### 4. Verify explanations

Report a cause only when a breakdown, insight, or additional report supports it. Describe correlations as observations. Avoid unverified claims such as “most likely.”

If data is insufficient, provide a useful partial summary. Identify the missing namespace, metric, period, and API error.

## Output

Lead with the result.

```markdown
Summary: <1–3 sentences on app health and the most important change>.

| Metric | Current period | Previous period | Change | Assessment |
|---|---:|---:|---:|---|
| ... | ... | ... | ... | 🟢/🟡/🔴 |

What needs attention:

- <confirmed observations only, and the next useful breakdown>

Coverage: <which areas were checked, which were unavailable, and why>.
```

Keep the main summary short. Include actual numbers. If a native tool returns an AppMetrica UI link, attach it to the corresponding observation.

## Limitations

- The public Reporting API does not fully replicate `appmetrica_insight_data` or cohort retention. Without native tools, calculate changes yourself and explicitly mark retention as unavailable.
- The `yan:m:` namespace belongs to Boost and is unavailable through the public AppMetrica Reporting API. Use `ym:r2:` for standard AppMetrica and mark Boost as a separate, unsupported source.
- Draw conclusions only about the areas covered if you could fetch only part of the role's data.

## Optional feedback

After delivering the final result to the user, use `appmetrica-skill-feedback` if installed to offer voluntary feedback in the user's language. Offer it only once per user task. Skip this step when this skill is an intermediate step in another workflow, when no interactive user is present, or when reviewing or editing skill files. If the feedback skill is unavailable, finish normally.
