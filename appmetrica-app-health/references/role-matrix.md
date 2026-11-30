# Roles and metrics

Use the public Reporting API prefixes below. Check API metadata before extending a metric set. Query each namespace separately.

## Product and analytics

Required areas:

| Area | Namespace | Public API metrics | Interpretation |
|---|---|---|---|
| Audience | `ym:u:` | `ym:u:activeUsers`, `ym:u:newUsers`, `ym:u:newUsersShare` | Growth in active or new users is positive. Investigate declines by platform, version, or source. |
| Sessions | `ym:s:` | `ym:s:sessions`, `ym:s:sessionsPerUser`, `ym:s:totalSessionDurationPerUser` | A decline in session frequency and time spent while the audience is stable or growing may indicate a change in product usage. |
| Retention | Native cohort tool | `appmetrica_retention_data` | Show cohort size and the share of returning users. Compare cohorts of similar maturity. |

Include `ym:ce2:` events only when the app's key events are known or metadata confirms the appropriate metrics. Never choose an arbitrary event for the user.

## Marketing

| Area | Namespace | Public API metrics | Interpretation |
|---|---|---|---|
| Acquisition | `ym:ts:` | `ym:ts:advInstallDevices`, `ym:ts:userClicks`, `ym:ts:clickToInstallConversion`, `ym:ts:impressions`, `ym:ts:impressionToInstallConversion`, `ym:ts:reengagedDevices` | Compare volume with conversion. If installs rise while conversion falls, break down results by source. |
| Attributed conversions | `ym:ae2:` | `ym:ae2:attributedEvents`, `ym:ae2:attributedDevices`, `ym:ae2:attributedSessions` | Verify metadata before use. If the API rejects the request, explicitly mark this area as unavailable. |

Investigate a notable change by repeating the request with a relevant breakdown by source, campaign, platform, or country. Keep dimensions from different namespaces separate.

## Monetization

Replace `CURRENCY` with a currency code such as `RUB` or `USD`.

| Area | Namespace | Public API metrics | Interpretation |
|---|---|---|---|
| Revenue | `ym:r2:` | `ym:r2:revenue<CURRENCY>`, `ym:r2:revenuePerDevice<CURRENCY>` | Distinguish changes in audience size from changes in monetization per device. |
| In-app | `ym:r2:` | `ym:r2:inappRevenue<CURRENCY>`, `ym:r2:inappRevenuePerDevice<CURRENCY>`, `ym:r2:inappRevenuePerPayingDevice<CURRENCY>` | An increase in total revenue alongside a decline per paying device may reflect a shift in the mix of payers. Verify with a breakdown before attributing a cause. |
| Ads | `ym:r2:` | `ym:r2:adRevenue<CURRENCY>`, `ym:r2:adRevenuePerDevice<CURRENCY>` | Compare total revenue and revenue per device. |

`yan:m:` is a Boost namespace. Do not substitute the public AppMetrica Reporting API for Boost.

## Development and QA

| Area | Namespace | Public API metrics | Interpretation |
|---|---|---|---|
| Crashes | `ym:cr2:` | `ym:cr2:crashes`, `ym:cr2:crashSessions`, `ym:cr2:crashesFreeSessionsPercentage`, `ym:cr2:crashesFreeDevicesPercentage` | More crashes and crash sessions are negative. Higher crash-free percentages are positive. |

Add errors (`ym:er2:`), ANRs (`ym:anr2:`), and technology (`ym:t:`) through a native tool or after checking metadata. Investigate the largest deterioration by app version, OS, or device when those dimensions are available.

## Thresholds and status

- 🟢 Improvement or stability within the acceptable range.
- 🟡 A change of at least 10% in either direction with insufficient evidence of its impact, or incomplete coverage.
- 🔴 A confirmed deterioration of at least 10% in a key metric, or a substantial loss of data coverage.

The threshold is a heuristic, not a product SLA. The user's own thresholds take precedence.
