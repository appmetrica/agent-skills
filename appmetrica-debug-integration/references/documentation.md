# Documentation for troubleshooting

Use this guide to locate pages for the selected technology and symptom,
then consult the relevant API reference, changelog, and migration guides.
Look up current timeouts, versions, and SDK rules there. If a link has moved,
locate the page in the official English documentation and read it.

## Native Android

- [SDK integration](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/quick-start)
  covers dependencies, build requirements, and activation.
- [Library features](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-features)
  covers processes and library behavior when relevant to the symptom.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-operations)
  covers events, payloads, consent, transmission, reporters, and buffering.
- [Tracking user activity](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-listen)
  covers lifecycle and sessions.
- [Logging](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-logs)
  and [Error descriptions](https://appmetrica.yandex.com/docs/en/sdk/android/analytics/android-errors)
  explain how to gather observations and investigate known errors.
- [Changelog](https://appmetrica.yandex.com/docs/en/sdk/android/changelog-android)
  Check applicability to the project version. A documented past failure
  does not establish the cause in the current build.

Gather the Gradle build variant, resolved dependencies, final manifest,
activation and analytics calls, and logs for the relevant process and run.

## Native iOS

- [SDK integration](https://appmetrica.yandex.com/docs/en/sdk/ios/analytics/quick-start)
  covers dependencies, modules, requirements, and activation.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/ios/analytics/ios-operations)
  covers events, call errors, transmission controls, and session settings.
- [Swift reference](https://appmetrica.yandex.com/docs/en/sdk/ios/analytics/swift/AppMetrica)
  provides an entry point. Select the app language and relevant configuration classes.
- [Changelog](https://appmetrica.yandex.com/docs/en/sdk/ios/changelog-ios)
  covers lifecycle changes and compatibility for the actual version.

Gather the Xcode target, scheme and configuration, dependency management method,
`Podfile.lock` or `Package.resolved`, application or scene lifecycle,
activation, build logs, and logs from the specific run. Locate lifecycle and logging
sections in the documentation for the selected version.

## Flutter

- [Installation and initialization](https://appmetrica.yandex.com/docs/en/sdk/flutter/analytics/quick-start)
  covers plugin setup and activation.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/flutter/analytics/flutter-operations)
  covers events, manual lifecycle management, transmission, and configuration.
- [Changelog](https://appmetrica.yandex.com/docs/en/sdk/flutter/changelog)
  covers Flutter/Dart compatibility and changes to the plugin and native dependencies.

Check `pubspec.lock`, native project settings, and resolved dependencies separately
for each OS. Trace calls from Dart through the plugin to native code.
A native SDK version listed in a changelog does not establish the build's resolved version.

## React Native

- [Installation and initialization](https://appmetrica.yandex.com/docs/en/sdk/react-native/analytics/quick-start)
  covers React Native CLI and Expo, native preparation, and builds.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/react-native/analytics/react-native-operations)
  covers events, transmission controls, and lifecycle.
- [Methods](https://appmetrica.yandex.com/docs/en/sdk/react-native/analytics/methods)
  and [Changelog](https://appmetrica.yandex.com/docs/en/sdk/react-native/changelog)
  cover API availability, settings, and version and architecture compatibility.

Check the package manager lockfile, CLI or Expo mode, the binary actually running,
React Native version and architecture, and the resolved Android and iOS SDKs.
Correlate JS subscriptions and native calls with the reproduction time.

## Unity

- [Installation and initialization](https://appmetrica.yandex.com/docs/en/sdk/unity/analytics/quick-start)
  covers installation, native dependency resolution, and activation.
- [Usage examples](https://appmetrica.yandex.com/docs/en/sdk/unity/analytics/unity-operations)
  covers events, transmission, lifecycle, and settings.
- [Methods](https://appmetrica.yandex.com/docs/en/sdk/unity/analytics/methods)
  and [Changelog](https://appmetrica.yandex.com/docs/en/sdk/unity/changelog)
  cover the API and version changes. Follow links to the official reference.

Identify the plugin installation method and version. Check `Packages/manifest.json`
and `packages-lock.json` when used, and resolved dependencies in the Android and iOS
exports. Distinguish the Editor from mobile builds. Inspect the project code
for objects or subscriptions that survive scene changes.

## Delivery and reports

- [Events](https://appmetrica.yandex.com/docs/en/data-collection/about-events)
  covers payload interpretation and differences between display and export.
- [Events report](https://appmetrica.yandex.com/docs/en/mobile-reports/events-report)
  covers the period, time zone, filters, metrics, and troubleshooting.
- [Logs API](https://appmetrica.yandex.com/docs/en/mobile-api/logs/about)
  provides unaggregated events and session starts. Before reading, select the endpoint
  and verify authorization, availability, the time axis, and limitations.

For session symptoms, use the Reports and workspaces navigation to locate the
selected report and metric definition. Possessing an SDK API key does not confer
API access. If a source is unavailable, state what the evidence can establish.
