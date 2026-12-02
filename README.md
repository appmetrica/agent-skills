# AppMetrica agent skills

Agent skills for integrating the AppMetrica SDK, diagnosing integration issues
and analyzing app data in AppMetrica.

The skills follow the [Agent Skills format](https://agentskills.io/specification)
and can be installed for Claude Code, Cursor, Codex and other agents supported
by the [`skills` CLI](https://github.com/vercel-labs/skills).

## Requirements

- Python 3, available as `python3`, for skills with bundled scripts. They use the
  standard library; funnel analysis also requires `zoneinfo` and an IANA
  time-zone database available to it.
- For report analysis, an AppMetrica app with collected data and an account
  with access to it.
  Bundled API scripts require an OAuth token in `APPMETRICA_OAUTH_TOKEN`.
  Event audit can also use a connected AppMetrica tool or an aggregate export.
- Node.js and `npx` for installation through the `skills` CLI. Check the
  [current CLI requirements](https://github.com/vercel-labs/skills#install-a-skill).

## Installation

From your project directory, run:

```bash
npx skills add appmetrica/agent-skills
```

See the
[CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-add)
for additional options and its
[network and telemetry behavior](https://github.com/vercel-labs/skills/blob/main/docs/troubleshooting.md#telemetry).

## Available skills

| Skill | Use when you want to… |
| :--- | :--- |
| [appmetrica-integrate-sdk](appmetrica-integrate-sdk/SKILL.md) | Add the SDK to an app and verify activation on first launch. |
| [appmetrica-debug-integration](appmetrica-debug-integration/SKILL.md) | Diagnose missing or duplicate events, unexpected session counts or build failures after SDK integration. |
| [appmetrica-reporting](appmetrica-reporting/SKILL.md) | Export aggregate audience, event, install or time-series reports as JSON or CSV. |
| [appmetrica-funnel-analysis](appmetrica-funnel-analysis/SKILL.md) | Build an event funnel, calculate conversions and identify drop-offs, with a CSV table and SVG visualization. |
| [appmetrica-event-audit](appmetrica-event-audit/SKILL.md) | Check event coverage against an industry profile (including Other), separately for Android and iOS, and get recommendations for missing signals and conversion event selection. |
| [appmetrica-app-health](appmetrica-app-health/SKILL.md) | Compare adjacent periods and get a summary for a product, marketing, monetization or development role. |
| [appmetrica-skill-feedback](appmetrica-skill-feedback/SKILL.md) | Send a voluntary rating or written feedback to the AppMetrica team through Yandex Forms. |

## Usage

### SDK integration and diagnostics

Open the app project and specify the app technology, target operating systems
and test build. For diagnostics, describe the symptom and how to reproduce it.

```text
Add AppMetrica to our Flutter app and verify the first launch on Android and iOS using the staging configuration.
In our Android staging build, tapping Checkout once produces two events. Trace the duplicate.
```

### Report analysis

For skills that use the bundled API scripts, obtain a token using the official
[API authorization instructions](https://appmetrica.yandex.com/docs/en/mobile-api/intro/authorization).
Make `APPMETRICA_OAUTH_TOKEN` available in the environment of the agent and its
Python processes, using your terminal or the agent application's environment
settings. Keep the token out of chat messages, configuration files and command
arguments.

Provide the app's numeric AppMetrica ID and your question. The ID is distinct
from the SDK API key; the Management API documents it as
[`application.id`](https://appmetrica.yandex.com/docs/en/mobile-api/management/applications/getapplication).
The agent asks for missing inputs and presents the result or saves reports at the selected location.

Example prompts (replace `123456` with your app ID):

```text
Export daily active users for app 123456 over the last seven complete days as CSV.
Build a registration funnel for app 123456: registration_started, verification_completed, registration_completed.
Audit events for my eCommerce app on Android and iOS over the last seven complete days.
Review app 123456 from a product perspective: compare the last seven complete days with the previous seven.
```

The bundled API scripts access `api.appmetrica.yandex.com` over HTTPS.
Data can be sampled, delayed or incomplete; review the result's coverage and
limitations before acting on it. Exported files may contain private app data
or user identifiers, so redact them before sharing.

## Skill structure

- `SKILL.md` — when to use the skill and the workflow to follow.
- `scripts/` (when present) — Python tools for API requests, calculations and report output.
- `references/` (when present) — configuration, methodology and supporting material.

See each skill for detailed inputs, outputs and diagnostics. For AppMetrica
service questions, contact
[AppMetrica support](https://appmetrica.yandex.com/docs/en/troubleshooting/feedback-new).
