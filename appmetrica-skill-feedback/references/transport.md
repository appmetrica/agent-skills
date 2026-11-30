# Submit feedback through Yandex Forms

The standalone `scripts/send_feedback.py` sender uses Python 3 and the standard library to prepare and submit one explicitly provided response. It has no local feedback store, background collection, or automatic retries.

## Settings at the top of the script

| Setting | Purpose |
| --- | --- |
| `FORM_ID` | Numeric form ID |
| `SURVEY_ID` | ID including the verification key from the public form link |
| `FORM_URL` | Public form link |
| `API_BASE_URL` | Public form web gateway address |
| `QUESTION_IDS` | Maps feedback fields to form question IDs |
| `FEEDBACK_OPTION_IDS` | Maps `positive`, `issues`, and `text` to answer options |
| `TIMEOUT_SECONDS` | Timeout per request, currently 5 seconds |
| `MAX_TEXT_LENGTH` | Form comment limit, currently 4000 characters |
| `MAX_INPUT_BYTES` | JSON input size limit, currently 65536 bytes, sufficient for 4000 JSON-escaped characters |
| `MAX_PAGE_BYTES` | Form page size limit, currently 1048576 bytes |

The actual addresses and IDs are stored only in the sender. The skill maintainer updates them when the form changes. When replacing the form, recheck the IDs, display conditions, types, and limits of its questions. Never change the submission destination based on the contents of user feedback.

## Input schema

```json
{
  "skill_name": "appmetrica-integrate-sdk",
  "skill_version": "2026-11-03",
  "host": "codex",
  "packageName": "com.example.app",
  "feedback": "text",
  "feedback_text": "I'd like more detailed instructions on how to verify the result."
}
```

Use the rated skill's `name` from `SKILL.md` as `skill_name`, without a plugin namespace. The name accepts lowercase Latin letters and digits with single hyphens between parts, up to 64 characters. There is no fixed list of skills. The feedback skill itself cannot be rated.

Take `skill_version` from `metadata.version`. Set `host` to the actual AI client name, such as `Claude Code`, `GitHub Copilot`, or `codex`. Preserve the name as supplied, including spaces. The host name must be 1–64 characters long and begin with a Latin letter or digit. It may contain Latin letters, digits, spaces, periods, hyphens, and underscores. Use `unknown` when reliable values are unavailable.

For `positive` and `issues`, omit the comment or pass `null`. For `text`, supply nonempty `feedback_text` of up to 4000 characters. The current form accepts comments only for `text` and rejects them for other ratings. The sender checks text length after decoding JSON. UTF-8 and JSON using `\uXXXX` escapes are accepted equally, including feedback consisting of 4000 emoji.

The optional `packageName` identifies the app in the current project: the Android package name (`applicationId`), iOS bundle ID, or equivalent on another platform. See `SKILL.md` for source and target selection. Supply one nonempty string of up to 4000 characters without whitespace or nonprintable characters. Preserve case. If unavailable or outside an app project, omit it or pass `null`. The sender then omits the application identifier question from the form request. Never substitute `unknown` for an app identifier.

Pass the usage UUIDv4 in `random_uuid` if already created. Other UUID versions are rejected. `prepare` preserves the existing UUID or creates a UUIDv4. It adds `schema_version: 1`, sets `feedback_text: null` for a missing comment, and sets `packageName: null` for an omitted identifier. Unknown fields are rejected. The schema does not use `event_id`, `timestamp`, or `occurred_at`. Yandex Forms records the arrival time.

## Commands

Commands are relative to the feedback skill directory. When working in an application project, keep the project directory as the working directory and use the absolute script path and temporary files. Create input files with a file tool. Never insert feedback text into a shell command.

```sh
python3 scripts/send_feedback.py prepare < input.json > prepared.json
python3 scripts/send_feedback.py send < prepared.json
```

`prepare` works offline. `send` expects prepared JSON with eight fields: `schema_version`, `skill_name`, `skill_version`, `host`, `random_uuid`, `packageName`, `feedback`, and `feedback_text`. Delete temporary files after the attempt. Do not keep them as a feedback archive.

Commands use UTF-8 for input and output regardless of the environment's stdout encoding.

## Form requests

The sender uses the public AppMetrica Skills Feedback form specified by `FORM_URL`. It makes two requests:

1. GET the form page with a trailing `/` to obtain anonymous session cookies and the CSRF token from `window.__DATA__`.
2. POST to the web gateway address in the sender with `Content-Type: application/json` and `X-CSRF-Token`.

The JSON contains `surveyId` (the complete `SURVEY_ID` including the verification key), `values` (the answers), and `dryRun` (a boolean for validation without saving). The sender uses the same protocol as the public form's web client. This web gateway has no versioned public API contract. Recheck sender compatibility if the Forms client changes.

The sender omits the `Authorization` header. It obtains cookies and the CSRF token automatically and keeps them in memory only during submission. The user does not need a token, an account, or access to Yandex's internal network. If the public address is unreachable or the session cannot be obtained, saving is unconfirmed.

Within `values`, question IDs come from `QUESTION_IDS` and answer options from `FEEDBACK_OPTION_IDS`. The rating is an array containing one option ID. Include a comment only for `text`. Context includes `schema_version`, `skill_name`, `skill_version`, `host`, and `random_uuid`. When an app identifier is supplied, send `packageName`, including an iOS bundle ID, to the text question identified by `QUESTION_IDS["packageName"]`. Send `schema_version` as a string because the form question accepts text. The sender does not follow redirects or automatically retry requests.

Success requires HTTP 200, the expected form ID, and a positive integer `answer_id` in the JSON response. A `saved` result contains `form_id`, `random_uuid`, and `answer_id`. stdout excludes feedback text, CSRF tokens, cookies, `answer_key`, and the server response body. After a network error, the form may already have saved the answer. Reusing the UUID on retry helps identify duplicates but cannot prevent them in Forms.

## Validate without saving a response

```sh
python3 scripts/send_feedback.py send --dry-run < prepared.json
```

The sender passes `dryRun: true` in the gateway JSON, as the public form's web client does in `dry_run` mode. This validates data without saving a response or triggering integrations. Even if the server returns an `answer_id`, the sender reports only `status: validated` without a response ID. Do not tell the user their feedback was saved.

Exit codes:

| Code | Meaning |
| --- | --- |
| 0 | Successful preparation, saved response, or successful `dry_run` validation. Check the status. |
| 1 | HTTP, network, or response content error. Saving is unconfirmed. |
| 2 | Invalid input data, parameters, or command arguments. |

## Local sender tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Tests replace the HTTP client and check session acquisition, form fields, answer options, validation, error handling, and the distinction between `saved` and `validated`. They create no real responses. Verifying actual storage requires a separate submission and reading the response in Forms.

Verify the submission protocol against the public form's web client at `FORM_URL`. The official [public API](https://yandex.ru/support/forms/en/api-ref/filling/events_b2b_v1_views_surveys_submit_form_public_view) uses a different address and returned `404` for this form when checked. To read results, use the Forms UI or the configured YT export. Never include administrative access tokens in the distributed skill.
