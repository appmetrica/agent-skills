"""Validate the Yandex Forms transport without saving real feedback."""

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from uuid import UUID


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "send_feedback.py"
SPEC = importlib.util.spec_from_file_location("appmetrica_feedback_sender", SCRIPT)
sender = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sender)


class FeedbackTests(unittest.TestCase):
    def event(self, **changes):
        data = {
            "skill_name": "example-skill",
            "skill_version": "2026-11-14",
            "host": "codex",
            "packageName": "com.example.App",
            "feedback": "text",
            "feedback_text": "Feedback: `command` $(do not execute)\nSecond line.",
        }
        data.update(changes)
        return sender.prepare_event(data)

    def opener(self, data=None, status=200, raw=None, error=None):
        if raw is None:
            if data is None:
                data = {"id": 13918213, "answer_id": 12345, "answer_key": "private-key"}
            raw = json.dumps(data).encode("utf-8")
        response = io.BytesIO(raw)
        response.getcode = lambda: status
        page = io.BytesIO(b'<script>window.__DATA__ = {"sdkEndpoint":"/gateway","csrfToken":"session-token"};</script>')
        page.getcode = lambda: 200
        opener = MagicMock()
        opener.open.side_effect = [page, error if error is not None else response]
        return opener

    def test_prepare_preserves_identity_and_text_without_network_access(self):
        with patch.object(sender, "build_opener") as factory:
            event = self.event()
            self.assertEqual(sender.prepare_event(event), event)
            defaults = sender.prepare_event({"skill_name": "another-team-workflow", "feedback": "positive"})
            for host in ("Claude Code", "GitHub Copilot", "claude-code"):
                with self.subTest(host=host):
                    self.assertEqual(self.event(host=host)["host"], host)
            for ensure_ascii in (False, True):
                with self.subTest(ensure_ascii=ensure_ascii):
                    emoji_event = self.event(feedback_text="😀" * 4000)
                    raw = json.dumps(emoji_event, ensure_ascii=ensure_ascii).encode("utf-8")
                    self.assertEqual(sender.prepare_event(sender.read_input(io.BytesIO(raw))), emoji_event)
        factory.assert_not_called()
        self.assertEqual(UUID(event["random_uuid"]).version, 4)
        self.assertEqual(defaults["skill_version"], "unknown")
        self.assertEqual(defaults["host"], "unknown")
        self.assertIsNone(defaults["packageName"])
        self.assertNotIn("package_name", sender.form_payload(defaults))
        self.assertIsNone(defaults["feedback_text"])
        self.assertEqual(set(event), {
            "schema_version", "skill_name", "skill_version", "host",
            "random_uuid", "packageName", "feedback", "feedback_text",
        })

    def test_validation_rejects_invalid_answers_and_extra_context_before_sending(self):
        cases = [
            {"prompt": "private context"},
            {"event_id": "old-id"},
            {"occurred_at": "2026-11-14T10:00:00Z"},
            {"timestamp": 123},
            {"schema_version": True},
            {"skill_name": "appmetrica-skill-feedback"},
            {"skill_name": "plugin:example-skill"},
            {"skill_version": []},
            {"host": "Claude\nCode"},
            {"packageName": ""},
            {"packageName": "   "},
            {"packageName": "com.example. App"},
            {"packageName": "com.example.App\n"},
            {"packageName": "com.example.\x00App"},
            {"packageName": "x" * 4001},
            {"packageName": 42},
            {"packageName": ["com.example.android", "com.example.ios"]},
            {"bundleId": "com.example.ios"},
            {"feedback": "skipped"},
            {"feedback_text": None},
            {"feedback_text": "   "},
            {"feedback_text": "x" * 4001},
            {"feedback": "positive"},
            {"feedback": "issues"},
            {"random_uuid": "not-a-uuid"},
            {"random_uuid": "00112233-4455-1677-8899-aabbccddeeff"},
            {"random_uuid": 42},
        ]
        with patch.object(sender, "build_opener") as factory:
            for changes in cases:
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    sender.send_event(dict(self.event(), **changes))
        factory.assert_not_called()
        self.assertEqual(len(self.event(feedback_text="x" * 4000)["feedback_text"]), 4000)

    def test_prepared_file_preserves_unicode_with_non_utf8_stdout(self):
        for text in ("Пример отзыва", "Feedback 😀"):
            with self.subTest(text=text), tempfile.TemporaryFile() as prepared:
                data = {"skill_name": "example-skill", "feedback": "text", "feedback_text": text,
                        "packageName": "com.example.App"}
                subprocess.run(
                    [sys.executable, str(SCRIPT), "prepare"],
                    input=json.dumps(data, ensure_ascii=False).encode("utf-8"),
                    stdout=prepared,
                    stderr=subprocess.PIPE,
                    env=dict(os.environ, PYTHONIOENCODING="cp1251"),
                    check=True,
                )
                prepared.seek(0)
                event = sender.read_input(prepared)
                opener = self.opener()
                with patch.object(sender, "build_opener", return_value=opener):
                    code, result = sender.send_event(event)
                values = json.loads(opener.open.call_args.args[0].data)["values"]
                self.assertEqual(values[sender.QUESTION_IDS["feedback_text"]], text)
                self.assertEqual(values["package_name"], "com.example.App")
                self.assertEqual((code, result["status"]), (0, "saved"))

    def test_post_uses_real_form_fields_and_requires_a_saved_answer(self):
        event = self.event(host="Claude Code")
        opener = self.opener()
        with patch.object(sender, "build_opener", return_value=opener):
            code, result = sender.send_event(event)
        request = opener.open.call_args.args[0]
        self.assertEqual(opener.open.call_args_list[0].args[0],
                         "https://forms.yandex.com/surveys/13918213.fbc76a421c8b9c1d7a5449fa001ce21deecc91d1/")
        self.assertEqual(request.full_url, "https://forms.yandex.com/gateway/root/form/postSurvey")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(request.get_header("X-csrf-token"), "session-token")
        body = json.loads(request.data)
        self.assertEqual(body["surveyId"], "13918213.fbc76a421c8b9c1d7a5449fa001ce21deecc91d1")
        self.assertIs(body["dryRun"], False)
        self.assertEqual(body["values"], {
            "appmetrica_skills_feedback_variants": ["1794396882328"],
            "appmetrica_skills_feedback_full_comment": event["feedback_text"],
            "schema_version": "1", "skill_name": "example-skill",
            "skill_version": "2026-11-14", "host": "Claude Code",
            "random_uuid": event["random_uuid"],
            "package_name": "com.example.App",
        })
        self.assertEqual(opener.open.call_args.kwargs["timeout"], 5)
        self.assertEqual(opener.open.call_count, 2)
        self.assertEqual((code, result["status"], result["answer_id"]), (0, "saved", 12345))
        self.assertNotIn("feedback_text", result)
        self.assertNotIn("private-key", json.dumps(result))
        self.assertNotIn("session-token", json.dumps(result))

    def test_application_identifiers_use_one_form_field_and_null_is_omitted(self):
        for identifier in ("com.example.android.debug", "com.example.iOS-App", None):
            with self.subTest(identifier=identifier):
                event = self.event(packageName=identifier)
                self.assertEqual(sender.prepare_event(event)["packageName"], identifier)
                opener = self.opener()
                with patch.object(sender, "build_opener", return_value=opener):
                    code, result = sender.send_event(event)
                values = json.loads(opener.open.call_args.args[0].data)["values"]
                if identifier is None:
                    self.assertNotIn("package_name", values)
                else:
                    self.assertEqual(values["package_name"], identifier)
                self.assertNotIn("packageName", values)
                self.assertNotIn("bundleId", values)
                self.assertEqual((code, result["status"]), (0, "saved"))

    def test_ratings_map_to_form_choices_without_a_comment(self):
        for rating, choice in (("positive", "9008993651405862"), ("issues", "1794396867474")):
            with self.subTest(rating=rating):
                opener = self.opener()
                with patch.object(sender, "build_opener", return_value=opener):
                    code, result = sender.send_event(self.event(feedback=rating, feedback_text=None))
                payload = json.loads(opener.open.call_args.args[0].data)["values"]
                self.assertEqual(payload["appmetrica_skills_feedback_variants"], [choice])
                self.assertNotIn("appmetrica_skills_feedback_full_comment", payload)
                self.assertEqual((code, result["status"]), (0, "saved"))

    def test_dry_run_never_reports_an_answer_as_saved(self):
        opener = self.opener()
        with patch.object(sender, "build_opener", return_value=opener):
            code, result = sender.send_event(self.event(), dry_run=True)
        self.assertIs(json.loads(opener.open.call_args.args[0].data)["dryRun"], True)
        self.assertEqual((code, result["status"]), (0, "validated"))
        self.assertNotIn("answer_id", result)

    def test_unexpected_success_responses_never_confirm_storage(self):
        cases = [
            (200, b'{}'), (200, b'null'), (200, b'not-json'), (200, b'\xff'),
            (200, b' ' * (sender.MAX_INPUT_BYTES + 1)),
            (200, b'{"id":13918213,"answer_id":1,"answer_id":2}'),
            (200, b'{"id":13918213,"answer_id":true}'),
            (200, b'{"id":13918213,"answer_id":0}'),
            (200, b'{"id":13918213,"answer_id":"12345"}'),
            (200, b'{"id":42,"answer_id":12345}'),
            (204, b''), (202, b'{}'),
        ]
        for status, raw in cases:
            with self.subTest(status=status, raw=raw[:60]):
                opener = self.opener(status=status, raw=raw)
                with patch.object(sender, "build_opener", return_value=opener):
                    code, result = sender.send_event(self.event())
                self.assertEqual((code, result["status"]), (1, "not_confirmed"))
                self.assertNotIn("answer_id", result)
        for raw in (b'<html>Form unavailable</html>',
                    b'<script>window.__DATA__ = {"sdkEndpoint":"/gateway"};</script>'):
            with self.subTest(page=raw):
                opener = self.opener()
                page = io.BytesIO(raw)
                page.getcode = lambda: 200
                opener.open.side_effect = [page]
                with patch.object(sender, "build_opener", return_value=opener):
                    code, result = sender.send_event(self.event())
                self.assertEqual((code, result["status"]), (1, "not_confirmed"))
                opener.open.assert_called_once()

    def test_http_errors_and_network_failures_do_not_retry_or_echo_server_text(self):
        errors = [
            HTTPError("https://example.test/", status, "private response", {}, None)
            for status in (307, 400, 403, 404, 422, 429, 503)
        ] + [URLError("private network details"), TimeoutError()]
        for error in errors:
            with self.subTest(error=repr(error)):
                opener = self.opener(error=error)
                with patch.object(sender, "build_opener", return_value=opener):
                    code, result = sender.send_event(self.event())
                self.assertEqual(opener.open.call_count, 2)
                self.assertEqual((code, result["status"]), (1, "not_confirmed"))
                self.assertNotIn("private", json.dumps(result))
        self.assertIsNone(sender.NoRedirect().redirect_request(
            None, None, 307, "redirect", {}, "https://another.example/"))


if __name__ == "__main__":
    unittest.main()
