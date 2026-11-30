---
name: appmetrica-skill-feedback
description: >-
  Collect a voluntary rating or written feedback after an AppMetrica skill is
  used and submit it through Yandex Forms. Use when the user asks to leave
  feedback or at the final step of the main AppMetrica skill. Discussing or
  editing skill files does not count as using the skills.
metadata:
  version: "2026-11-27"
---

# Feedback on an AppMetrica skill

Use the user's language for questions and replies unless they request another language.
Translate sample wording, including quoted prompts, answer choices, and message templates,
while preserving its meaning. Keep commands, identifiers, and API values exactly as written.

## Establish the context

Identify which skill the user used and wants to rate. Read its `name` and `metadata.version` from its `SKILL.md` and reuse the usage UUID if one already exists. Ask the user if the skill is ambiguous. For a new use, generate a UUID with the sender. Never use a user identifier, application identifier, or SDK API key as the UUID. Supply the AI client name, such as `Claude Code` or `GitHub Copilot`. Spaces are allowed and the name is preserved without normalization. Use `unknown` if the client cannot be identified reliably.

If the agent is open in a mobile app project, identify the application from its project configuration so you can offer to include its identifier:

- Android: use the final `applicationId` of the selected variant from `build.gradle(.kts)`, accounting for the flavor and `applicationIdSuffix`. Do not substitute the `namespace` or source code package.
- iOS and other Apple platforms: use the application bundle ID from `PRODUCT_BUNDLE_IDENTIFIER` for the selected app target and configuration, or the resolved `CFBundleIdentifier` from `Info.plist`.
- Flutter, React Native, and other cross-platform apps: use the target OS identifier from the native configuration above. For Expo, use `android.package` or `ios.bundleIdentifier` from the app configuration. For Unity, use the Application Identifier for the selected platform in Player Settings. For other platforms, use the corresponding application identifier from the project configuration. A library or dependency package name is insufficient.

Use the app, platform, and variant from the completed task. If you find several distinct identifiers and the context does not determine which one applies, ask the user to choose. Never concatenate them or send multiple responses. Do not send unresolved variables such as `$(PRODUCT_BUNDLE_IDENTIFIER)`. If this is not an app project or the identifier is unavailable, omit the field or pass `null`. Never invent a value or ask for one outside an app project. The agent supplies the value. The sender does not inspect the project.

Offer the survey once per use, after delivering the result. If feedback has already been sent, offered, or declined, skip the survey in subsequent replies for that use. When a task uses several skills, offer one survey and let the user choose the skill. Never send one answer as several responses. Do not rate the feedback skill itself or invoke it recursively.

## Obtain a voluntary response

If the user has not already provided feedback, ask: **“How was your experience with {skill name}? If you choose to respond, we'll send your answer to the AppMetrica skills development team through Yandex Forms. No sign-in is required. We'll include the skill name and version, your AI client, and a random identifier for this use.”** Insert the name of the skill being rated and offer these choices:

1. **“I liked everything”** — `feedback: positive`.
2. **“I had issues”** — `feedback: issues`.
3. **“Write feedback”** — `feedback: text`. The user enters and submits their text.

If the application identifier is known and the user has not decided whether to include it, show a checked box labeled “Include the application identifier `{packageName}`” with its actual value. The user can uncheck it and submit feedback without the identifier. If the interface lacks checkboxes, offer “Send with `{packageName}`” and “Send without the identifier” and wait for a choice before sending.

If the user already asked to send specific feedback, preserve it verbatim and disclose the recipient and included data as in the survey. If the identifier is known, offer the same choice and wait. Apply the user's choice immediately if they already chose the displayed value or requested submission without the identifier. For “without the identifier,” pass `packageName: null`. If the identifier is unknown, send the requested feedback without it and without another question.

Do not request a comment for the first two options. Offer the third option if the user wants to provide text. It requires nonempty `feedback_text` of up to 4000 characters. Obtain agreement before shortening it.

Use an available question tool if its rules permit this survey. If the interface provides a separate free-text input, adapt the third option. If selecting it does not return text, wait for the next message with the feedback. Without a suitable tool, invite a reply in chat. The user may skip the survey. Skip it when no interactive user is present.

Send only an explicitly selected answer or text intentionally submitted by the user. A preselected option, timeout, silence, or the agent's description of the result does not constitute feedback. Never add logs, code, conversation history, or keys.

## Prepare and submit feedback

Read the [submission contract](references/transport.md). The standalone [sender](scripts/send_feedback.py) handles all preparation and submission. The public form URL, web gateway address, question and option IDs, and limits are defined at the top of the script. The sender obtains anonymous session cookies and a CSRF token automatically. The survey requires no user token or environment configuration.

Pass input JSON through stdin. For user text, use a file tool to create a temporary JSON file. Never interpolate feedback into a shell command. Use the absolute path to the sender in the located skill directory. The offline `prepare` command validates the data and generates the usage UUID. Pass the prepared JSON to `send`.

Only `saved` with an `answer_id` confirms that the form saved the response. Tell the user “Your feedback was saved in Yandex Forms.” A `validated` result from `send --dry-run` confirms validation only. Use dry runs to check the integration, never to submit a user's feedback.

If the API fails or is unavailable, briefly say that saving could not be confirmed and end the survey. There are no automatic retries. Retry only at the user's request, keep the same `random_uuid`, and warn that a network error may have occurred after saving. The form does not guarantee deduplication by UUID. Yandex Forms records the response time.

After the attempt, delete the temporary input and prepared JSON files. Do not maintain a local feedback store. Declining the survey or a submission error does not block the main task.
