---
name: appmetrica-funnel-analysis
description: >-
  Analyze AppMetrica event sequences as funnels with a conversion table and SVG. Use to
  build, recalculate, compare, and investigate funnels. For a single aggregate report,
  use appmetrica-reporting.
metadata:
  version: "2026-12-02"
---

# AppMetrica funnel analysis

Use the user's language for questions and replies unless they request another language.
Translate sample wording, including quoted prompts, answer choices, and message templates,
while preserving its meaning. Keep commands, identifiers, and API values exactly as written.

Collect funnel parameters one question at a time, then run a reproducible calculation with `scripts/funnel.py`. The Logs API provides custom events, session starts, and E-commerce actions. In `users` mode, the presence of a matching active session start determines the session type. The Reporting API provides segments and fallback classification for offline exports.

## Inputs

API requests require Python 3 and the `APPMETRICA_OAUTH_TOKEN` environment variable. Checking prepared files requires no token.

Skip inputs already supplied. Ask for just the next unknown parameter per turn:

1. Application ID.
2. Period.
3. Ordered steps, including each step's name, alternative events (OR), and parameter filters for each event.
4. Whether arbitrary events may occur between steps.
5. Whether all steps must occur in one session or can span sessions. Describe this as a condition for linking events, independent of the time limit.
6. Ask specifically, “How much time can elapse between the first and last steps: for example, 30 minutes, 24 hours, 7 days, or no limit?” Avoid the words “session” and “completion” here. The user has already answered whether steps can span sessions.
7. Ask simply, “Count users or devices?” Preserve the selected semantics: `users` includes foreground events only, and `devices` includes both foreground and background events.
8. Segment. An explicit choice of no segment is also an answer.

Before making requests, show the collected configuration and ask for confirmation. Proceed once every item is known and confirmed.

## Workflow

Run the commands below from this skill's directory. Resolve relative paths from there. Replace `/absolute/path/...` with absolute input and output paths.

1. Create a JSON configuration following the [configuration schema](references/config.md).
2. Run:

   ```bash
   python3 scripts/funnel.py \
     --config /absolute/path/funnel-config.json \
     --output-dir /absolute/path/funnel-result
   ```

3. To check safely without calling the API, provide prepared files:

   ```bash
   python3 scripts/funnel.py \
     --config /absolute/path/funnel-config.json \
     --events-json /absolute/path/events.json \
     --classification-json /absolute/path/classification.json \
     --segment-classification-json /absolute/path/segment-classification.json \
     --output-dir /absolute/path/funnel-result
   ```

   `--segment-classification-json` is required only when `segment_filter` is nonempty.

4. Inspect `result.json`. `data_quality.sampled` must be `false`. `data_quality.classification_ambiguities`, `data_quality.classification_missing`, `data_quality.classification_count_mismatch`, `data_quality.segment_partial_keys`, and `data_quality.segment_extra_rows` must all be `0`. For `users`, also check that `session_classified_foreground` and `session_classified_background` are present. Each entry in `data_quality.completeness_checks` must satisfy `ratio >= 0.995`. A lower ratio indicates an incomplete Logs API export and the script stops the calculation. If `warnings.same_second_groups > 0`, report ranges from `count` to `count_upper` instead of a single exact count.
5. Open `summary.md`, `funnel.csv`, and `funnel.svg`. Finish when the files exist, the numbers agree across all three formats, and the result identifies the largest absolute and relative drops.

## Output

Report the following:

- The calculation configuration.
- The chosen metric at each step.
- Relative and absolute conversion.
- The largest drop in the funnel.
- Data limitations, including sampling, events with ambiguous order within one second, incomplete classification, or delayed data.
- Links to the table, summary, and SVG.

Exclude raw device identifiers from the response.

## Limitations

- Link and count by unique `appmetrica_device_id`.
- `devices` includes foreground and background sessions.
- `users` includes only events from foreground sessions.
- A step can match multiple events through OR. Each event may have filters on `event_json`.
- For app launches use source `session_start` and event `start`. For E-commerce purchases use source `ecommerce` and event `purchase`.
- One window applies to the entire funnel, from the first step's event to the current step reached.
- Single-session mode links events by device, installation, `session_id`, and session type. The time window still applies.
- One setting controls intermediate events for the entire funnel.
- Never silently default a missing parameter or present sampled or ambiguous results as exact.

## Troubleshooting

For API errors, incomplete exports, or ambiguous event order, consult the [methodology and troubleshooting guide](references/methodology.md). It covers sampling, classification, Logs API limitations, and the conditions that stop a calculation.

## Optional feedback

After delivering the final result to the user, use `appmetrica-skill-feedback` if installed to offer voluntary feedback in the user's language. Offer it only once per user task. Skip this step when this skill is an intermediate step in another workflow, when no interactive user is present, or when reviewing or editing skill files. If the feedback skill is unavailable, finish normally.
