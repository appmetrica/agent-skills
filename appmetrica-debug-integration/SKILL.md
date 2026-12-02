---
name: appmetrica-debug-integration
description: >-
  Diagnose AppMetrica integration failures in native Android/iOS, Flutter,
  React Native, and Unity apps. Use when events are missing or duplicated,
  session counts, durations, or event associations are incorrect, or an app fails
  to build after SDK integration.
  Investigate the cause and fix the existing integration when requested.
metadata:
  version: "2026-12-02"
---

# Diagnose an AppMetrica integration

Use the user's language for questions and replies unless they request another language.
Translate sample wording, including quoted prompts, answer choices, and message templates,
while preserving its meaning. Keep commands, identifiers, and API values exactly as written.

Establish the expected and observed behavior. For an explanation-only request, inspect the project and report your findings without changing the app. When asked for a fix, make the smallest justified change and repeat the check. This skill can diagnose an integration independently of other skills.

## Collect the essential facts

Read the request, project, and supplied results before asking for information. Record only what the symptom requires.

- Identify the app technology (native Android, native iOS, Flutter, React Native, or Unity). List affected OSes separately from other target OSes.
- Record the app version, module or target, build variant, and environment. For build failures, include the command, the first meaningful error, and relevant toolchain versions.
- Identify the SDK or plugin version and the resolved native SDK versions on each OS. Distinguish declared ranges from resolved versions and mark unknowns.
- Inspect the analytics layer, activation, call order, transmission settings, consent state, API key source, and selected AppMetrica application or reporter.
- Record the smallest reproduction: steps, expected and actual results, device and OS, time with time zone, relevant logs, and report interval.

A compilation error does not require a report. Without a test API key, inspect the configuration path and check the available code and build. Never substitute a borrowed, production, or dummy key. Missing access to logs, devices, or reports limits verification and cannot establish an SDK fault.

## Establish the documented behavior

On each invocation, before recommending SDK behavior or making changes, read the relevant official English AppMetrica pages using the [documentation guide](references/documentation.md). Start with the selected technology and symptom. For a plugin, check its API and compatibility. Verify native behavior against the resolved SDK version separately for each OS. Verify OS support in the SDK or plugin documentation as well.

Use only pages read during this task for methods, parameters, dependencies, call order, settings, defaults, sessions, delivery, and reporting behavior. Check applicability against the API reference, changelog, and migration guides. Verify native SDK rules before applying them to plugins. Read the pages themselves instead of relying on snippets, model memory, or local summaries.

Application code shows what was configured and where calls originate. Logs and reports show what happened in a particular run. None establishes the SDK contract on its own. If documentation is incomplete, unavailable, contradictory, or unclear for the version, identify the exact gap and request the relevant official section. Continue independent checks and requested changes that do not depend on that information. Never invent settings or delivery guarantees.

## Test hypotheses in sequence

Select the appropriate [symptom checks](references/symptom-checks.md). Start with the verifiable step closest to the symptom. For each hypothesis, identify in advance what observation would confirm or refute it, perform the smallest check, and update the conclusion. Choose the next check based on the result.

Trace the relevant steps from resolved dependencies through activation and call order, transmission settings and consent, lifecycle, the event call and payload, delivery, and the selected report and filters. Verifying an earlier step cannot establish that a later one succeeded. For build errors, establish the cause of the failure first. Static analysis of independent components can continue when the app cannot run.

Keep separate investigation records:

| Status | What to record |
| --- | --- |
| Fact | Specific observation, source or file, configuration, and time when applicable |
| Hypothesis | Proposed link to the symptom and a check that distinguishes it from other explanations |
| Missing data | What is unknown, which conclusion that limits, and how to obtain the minimum evidence |

Preserve the analytics architecture, event schema, environment selection, and consent mechanism. Respect the user's collection decision and avoid a second activation for diagnostics. Changing versions, timeouts, routing, and lifecycle together obscures the cause. Add diagnostic logs or a control call only within the request and test environment, following the version's documentation. Exclude keys, tokens, and user form contents.

Call a cause proven only when the evidence connects a specific condition to the symptom and the check distinguishes it from the remaining explanations. Timing relative to an SDK update or a missing report row alone proves neither. Report the evidence for a code defect separately from the evidence that it caused the observed symptom.

## Apply the requested fix and repeat the original scenario

Make the smallest change justified by the facts and the applicable documentation. Preserve existing dependencies and configuration. Upgrade the SDK only when the diagnosis justifies it and the task includes it. For nontrivial logic, add a focused check for the cause using the project's existing test tools.

After the change, build for each selected OS. Before repeating a scenario that sends analytics, verify that the SDK or reporter handling that call targets a test AppMetrica application. If you cannot verify the route or the call targets production, use existing logs and report that repeat transmission was not verified. With a confirmed test route, reproduce the scenario under comparable conditions, consent, and environment. For sessions, repeat the same foreground/background sequence and intervals. For duplicates, use the same number of actions and repeated callbacks. For build errors, repeat the same command and configuration. Record before-and-after differences and remove temporary diagnostic changes once unnecessary. If you enabled AppMetrica logging, verify it is disabled in the shipping build configuration. If logging remains enabled intentionally, identify the build variant in the result.

Confirm receipt in the corresponding test AppMetrica application during the reproduction interval, accounting for OS, version, time zone, and filters. Link the record to the specific run using, for example, isolated test traffic or an authorized installation identifier. If the source cannot establish this link, mark delivery from that run as unverified. Check documented metric definitions, delays, and source limitations. A method call, absence of errors, or a transmission log alone cannot confirm an event in a report or API. If exact counts or parameter types matter, check that the source can establish them.

If the cause remains unknown, give one concrete next step that distinguishes the remaining hypotheses, or make a minimal data request using the [symptom checks](references/symptom-checks.md). Continue any independent work you can verify.

## Report the result

State the symptom, environment, app technology, OSes, and versions with sources. Distinguish the proven cause, remaining hypotheses, and missing evidence. List actions taken, files changed (or that no edits were made for an explanation-only request), and the outcome of repeating the scenario. Fill in one row per target OS:

| OS / configuration | Build | Runtime observations | AppMetrica data |
| --- | --- | --- | --- |
| Each target OS | Command and final result | Scenario, time, before/after | Application, interval, report/API, and result |

Mark a build successful only after the command finishes successfully. For an unavailable or inapplicable check, write “not verified” and explain why. Explicitly list unverified OSes. A fixed build alone does not establish that delivery is fixed. Cite the English documentation sections you read alongside SDK conclusions, with the access date, applicable version, and limits of the evidence.

## Optional feedback

After delivering the final result to the user, use `appmetrica-skill-feedback` if installed to offer voluntary feedback in the user's language. Offer it only once per user task. Skip this step when this skill is an intermediate step in another workflow, when no interactive user is present, or when reviewing or editing skill files. If the feedback skill is unavailable, finish normally.
