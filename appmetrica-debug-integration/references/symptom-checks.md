# Checks by symptom

Choose one branch based on the original symptom. These are avenues to investigate. Verify the actual behavior and diagnostic methods in the [documentation](documentation.md) for the project version before drawing conclusions about causes or SDK behavior.

## The app fails to build after SDK integration

Reproduce the original command for the same target and configuration. Isolate the first meaningful error and its context. Distinguish dependency resolution, compilation, linking, and packaging errors. Compare the error with the resolved SDKs, plugin, toolchain, and requirements for the selected version.

Check relevant changes to dependencies, modules, imports, and native code. A plugin in the top-level lockfile does not establish that its native libraries are linked into the failing target. Avoid updating the entire environment or deleting lockfiles or caches without cause. Verify the fix by running the same build to successful completion. Runtime behavior and analytics receipt require separate evidence.

## Events are missing

First establish that the reproduction and report use the same app, test environment, OS, version, interval, and time zone. Check access to the report and its filters. Locate the first step without evidence:

1. Did the action reach the analytics layer and the intended adapter? Inspect branching, consent, configuration, and the actual event name and parameters.
2. Trace the specific event call to the main SDK object or reporter. Establish which API key it sends to and whether that key matches the app in the report. Check the version documentation for the initialization required on that path, then compare call order with code and logs.
3. Was the event accepted, stored, and transmitted? Use the available documented diagnostics and errors from this run. Verify each stage separately and leave stages without evidence unknown.
4. Did the data arrive and become available in the selected source? Check documented delays, the time axis, segments, hidden events, and report or API limitations.

An empty report does not identify where an event was lost. If the SDK logs transmission and you lack report access, record only the log observation. Consider forcing transmission only as a documented diagnostic step when needed. Flushing continuously is not a general fix.

## Events are duplicated

Reproduce a known number of actions in an isolated test interval. Compare application and SDK call counts and, when available, individual server records. Investigate repeated subscriptions or callbacks, re-rendering, result redelivery, retries, scenes, multiple adapters, and routing by key or reporter. Treat these as hypotheses about the application.

Distinguish a fresh user attempt from a technical retry of the same operation. Use the documentation to verify the metric being compared. Check whether parameter rows or different report aggregates have been mistaken for separate events. One call site in code does not prove a single runtime invocation. Prevent duplicates at the confirmed source while preserving new user actions and the event schema. Avoid masking an unknown cause with a global event limiter.

## Sessions are counted incorrectly

Identify the discrepancy in session count, duration, or event association. Distinguish the business definition of a session from the documented metric. Record the launch, foreground/background transitions, return, termination, and time intervals. Read explicit settings from the project and look up any implicit defaults in the documentation for its version.

Compare automatic and manual lifecycle handling, call owners, settings, and actual plugin and native activation. Check additional reporters, processes, or scenes only if they participate in the scenario. Compare logs with the available session data and metric definition for the same interval. Avoid changing the timeout or session accounting solely to match an expectation.

## Minimal request for missing evidence

Request only missing evidence that distinguishes the current hypotheses. For example, once the call is confirmed but delivery is unknown:

> Please share one reproducible example with the time and time zone, test AppMetrica application and event name, a log excerpt around the call or transmission, and what the report shows for that event in the same interval, including the filters used. Omit the key and tokens.

Remove anything already known from the request. For a build failure, the first meaningful error with context and the command and configuration suffice if missing. For sessions, request missing lifecycle transitions and intervals. For duplicates, ask for the action count and evidence of repeated calls. Avoid requesting a full project archive and all logs when a single check can distinguish the remaining explanations.
