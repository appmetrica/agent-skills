# Hybrid funnel calculation

## Sources

The Logs API provides raw data from three supported sources: custom events (`events`), active session starts (`sessions_starts`), and E-commerce actions (`ecommerce_events`). Custom and E-commerce events include `session_id`, `installation_id`, and `appmetrica_device_id` but omit `session_type`.

Each Logs API request is split into non-overlapping local calendar days. This reduces the size of each prepared file and helps prevent silent truncation of a large weekly response. For custom events, `event_json` is included in `fields` only when a step filters that event by parameters. Otherwise the export includes only identification, time, and session fields.

In `users` mode the script also fetches starts from the previous day to cover events just after midnight in sessions that began before the report period. A custom or E-commerce event is classified as foreground if a start exists for the same `(appmetrica_device_id, session_id)` at or before the event. Remaining rows are classified as background. Starts from the buffer day are used only for classification and never count toward the first funnel step.

The Reporting API supplies segments and fallback classification for offline input files. Custom event queries request the following:

- `ym:ce2:device`;
- `ym:ce2:session`;
- `ym:ce2:sessionType`;
- `ym:ce2:eventLabel`;
- `ym:ce2:dateTime`;
- The `ym:ce2:allEvents` metric.

For E-commerce, use the corresponding dimensions in the `ym:ec2` family: `device`, `session`, `sessionType`, `ecomType`, and `dateTime`, with the `ym:ec2:ecomEvents` metric.

Reporting API requests use the configured report time zone and hourly intervals. For large applications, a full-day request with high-cardinality dimensions may be rejected as too complex. Match events by `(source, device, event, report second)`. The Reporting API `session` dimension is a composite representation and differs from raw `session_id`, so it is excluded from the join key. Exact calculation stops if one key maps to several installations or to both foreground and background.

An E-commerce purchase can expand into multiple raw item rows. This does not inflate the step count because each device counts at most once per step. Repeated rows are retained to check event order.

## Modes

- `devices` with no segment and sessions unrestricted uses the Logs API directly.
- `devices` in single-session mode uses fallback classification because `session_id` is unique only in combination with session type.
- With a segment, every mode first strictly reconciles the full unfiltered classification with the Logs API, then uses a separate filtered request as a mask.
- `users` links events with active session starts and keeps only `foreground` events.

Current limitations of exact calculation:

- A funnel with `session_start` and `session_scope: one` is unsupported because the starts export lacks `installation_id`, which the complete session key requires.
- Segments cannot be applied to mixed funnels combining `event`, `session_start`, and `ecommerce` because the Reporting API provides no single exact mask across all three sources.
- The one-day buffer covers typical sessions crossing midnight. If the product intentionally keeps active sessions open for more than a day, extend the session-start export period.

If a key contains both foreground and background events, the Logs API cannot identify the type of a specific raw row, and the calculation stops as ambiguous. It also stops if a segment selects only some rows of one key and type, since it is impossible to identify which `event_json` values belong to the segment.

## Accuracy

After collecting custom events, the script compares the unique device count in the Logs API with the Reporting API `ym:ce2:devices` metric for the same event and session type. A Logs API count below 99.5% of the aggregate is incomplete and stops the calculation. The small tolerance accounts for late arrivals and the time between snapshots.

The Reporting API may sample data. Any page with `sampled=true` stops segment calculation or fallback classification. To continue, narrow the period or segment and repeat the request.

The current incomplete day can change between Logs API export preparation and hourly Reporting API queries. Any discrepancy stops exact calculation. For reproducibility, use a completed period or an explicitly recorded cutoff at which the data has stabilized.

Event timestamps have one-second resolution. Logs API row order is not authoritative. When intermediate events are allowed, the script computes two bounds. For the lower bound it orders later-step events before earlier-step events within a second. For the upper bound it reverses that order. `count` stores the conservative bound and `count_upper` the optimistic bound. When intermediate events are disallowed, ambiguity stops calculation because reordering arbitrary events changes the strict sequence.

## Sequence matching

When intermediate events are allowed, look for a subsequence matching the steps. For each step reached, keep the latest possible starting time. A later start dominates an earlier one because it leaves more time within the overall window.

When intermediate events are disallowed, retain only candidates that advanced on the current event. Any other event breaks the sequence. The current event can simultaneously start a new attempt at step one.

Each device counts at most once per step.

## Troubleshooting

- `401` indicates a missing or invalid OAuth token.
- `403` indicates the user lacks access to the application.
- Logs API `202` means the export is still being prepared. The script polls until timeout.
- `sampled=true` means the Reporting API returned sampled data. Exact calculation stops.
- `ambiguous classification` means the fallback Reporting API classification could not determine a unique session type for offline data. Exact calculation stops.
- `segment mask cannot be applied exactly` means the segment selected only some indistinguishable events. Exact calculation stops.
- If different steps have events in the same second, the result includes conservative lower and optimistic upper bounds when intermediate events are allowed. Otherwise, the calculation stops.
- For discrepancies on the current incomplete day, data may have changed between the two API snapshots. Suggest a completed period or a stabilized cutoff.
- Large reports are split into local calendar days automatically. Do not add `limit` to Logs API requests because the order and contents of a limited result are not guaranteed.
- Request `event_json` only for events with parameter filters. A weekly export requesting many fields can return fewer rows even with status `200`.
- `Logs API export appears incomplete` means the daily chunks returned fewer than 99.5% of the devices in the Reporting API aggregate. Retry the completed period later and keep the check enabled.
