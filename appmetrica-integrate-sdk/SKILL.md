---
name: appmetrica-integrate-sdk
description: >-
  Integrate the AppMetrica SDK into a native Android or iOS app or an app
  built with Flutter, React Native, or Unity using current official documentation,
  and verify the first launch.
  Use when adding AppMetrica, configuring activation, or verifying
  an initial integration.
metadata:
  version: "2026-12-02"
---

# Integrate the AppMetrica SDK

Use the user's language for questions and replies unless they request another language.
Translate sample wording, including quoted prompts, answer choices, and message templates,
while preserving its meaning. Keep commands, identifiers, and API values exactly as written.

## Identify where to integrate

Identify the application technology: native Android, native iOS, Flutter,
React Native, or Unity. Separately establish which operating systems are in scope.
Identify the target application module, language, dependency manager,
startup entry point, and existing analytics layer. Check dependencies and
activation points in both application and native code to avoid adding
or activating AppMetrica twice.

For a first integration, determine whether each target OS has users of a version
without the SDK. If so, identify a marker of a previous launch that the older
version persists and that can be read before activation. Consult the selected SDK
or plugin documentation to determine how to account for this marker at first
activation. If no reliable marker is known, ask the app developer.

Preserve the SDK or plugin version chosen by the user and the project's
dependency management approach. For plugins, establish the plugin version and
the resolved native SDK versions when available in project dependencies.

## Consult the documentation

Every time you use this skill, before making recommendations or changes, read
the current official English AppMetrica documentation
(`https://appmetrica.yandex.com/docs/en/`) for the selected technology:

- [Android](references/android.md) documentation starting points.
- [iOS](references/ios.md) documentation starting points.
- [Flutter](references/flutter.md) documentation starting points.
- [React Native](references/react-native.md) documentation starting points.
- [Unity](references/unity.md) documentation starting points.

For Flutter, React Native, and Unity, start with the relevant plugin documentation.
Verify available methods, settings, and compatibility for the selected plugin
version. Consult the native SDK documentation when the plugin instructions
or task require native configuration. Account for the project's SDK versions.

Use only official documentation read during the current task for information
on dependencies, versions, modules, methods, parameters, defaults, call order,
and SDK behavior. This also applies to initialization, consent to send data,
sessions, processes, reporters, and diagnostics.
Do not rely on model memory, previous tasks, or local summaries.
Use search results to locate pages, then read the pages themselves.

Follow documentation links to the relevant sections, API references,
changelogs, and migration guides. For each method you use and each decision
based on SDK behavior, locate a supporting section and verify that it applies
to the selected SDK or plugin version. A version in an example does not
establish the latest release. When selecting a new version, use documented
release and compatibility information.

Use application code to understand the existing integration and decide where
to make changes. Use documentation to establish SDK behavior. If the code
differs from the documentation, describe the discrepancy. If the documentation
is unavailable, incomplete, or of uncertain applicability to the version, identify
the missing information and request access or the contents of the official page.
Continue independent project inspection. Avoid unverified calls or settings,
and never present an assumption as established SDK behavior.

Ask for the SDK API key and environment if the configuration does not identify them.
If the key is unavailable, prepare the integration using the existing configuration
mechanism and explicitly state that a run with real data is still pending.

## Integrate and activate

Add the required dependencies and initialization within the existing application
architecture, following the documentation you read for the selected SDK or plugin version.
Determine the order of configuration, activation, and analytics calls from the relevant
documentation, accounting for how application components start.

Respect the app's existing decisions about consent to send data and the use of
optional features. Apply those settings to the new integration in the documented way.
Verify the expected behavior of sessions and any features required by the task
against the documentation for the selected version.

For end-to-end verification, use a test configuration with a test API key.
First consult the documentation to establish the capabilities and coverage of
the verification method, including any use of an additional reporter.

## Verify the result

Build the relevant module or target for every selected OS.
If you can run the app, reproduce a launch and one agreed analytics scenario
in the test environment on each OS. Record the application version, time,
data source, and expected result.

For each OS with existing users, check two scenarios separately. First, launch
the SDK-enabled app after a clean install and verify in a report or via the API
that a new user was counted. Second, launch the version without the SDK, update
it while preserving its data, and launch the SDK-enabled version. Locate a control
event or session start from that specific launch in the report or API. Then verify
that the user was not counted as new after updating. If you cannot confirm data
from that launch, mark the update scenario as unverified.

Confirm data receipt using a report or an authorized API read for the same app
and time interval. Derive expected install, user, session, and event behavior
from the documentation you read for this scenario.

If device or report access is unavailable, complete the changes you can and
give concrete verification steps. For each selected OS, report separately what
the build confirmed, what you observed at runtime, and what appeared in AppMetrica.
Identify any OS for which verification is pending.

Report the application technology, target OSes, SDK or plugin version, confirmed
native dependency versions, changed files, how the key is supplied, and the
verification achieved. For explanation-only requests, provide instructions
without editing the project. Cite the English documentation sections you read
alongside the rationale for each method and SDK behavior. Include the access
date and selected version. Explicitly list any questions that remain
unverified.

## Optional feedback

After delivering the final result to the user, use `appmetrica-skill-feedback` if installed to offer voluntary feedback in the user's language. Offer it only once per user task. Skip this step when this skill is an intermediate step in another workflow, when no interactive user is present, or when reviewing or editing skill files. If the feedback skill is unavailable, finish normally.
