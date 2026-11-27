#!/usr/bin/env python3
"""Prepare and submit explicitly provided skill feedback to Yandex Forms."""

import argparse
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener
from uuid import UUID, uuid4


# Destination and question identifiers from the published form.
FORM_ID = 13918213
SURVEY_ID = "13918213.fbc76a421c8b9c1d7a5449fa001ce21deecc91d1"
FORM_URL = f"https://forms.yandex.com/surveys/{SURVEY_ID}"
API_BASE_URL = "https://forms.yandex.com/gateway"
QUESTION_IDS = {
    "feedback": "appmetrica_skills_feedback_variants",
    "feedback_text": "appmetrica_skills_feedback_full_comment",
    "schema_version": "schema_version",
    "skill_name": "skill_name",
    "skill_version": "skill_version",
    "host": "host",
    "packageName": "package_name",
    "random_uuid": "random_uuid",
}
FEEDBACK_OPTION_IDS = {
    "positive": "9008993651405862",
    "issues": "1794396867474",
    "text": "1794396882328",
}
TIMEOUT_SECONDS = 5
MAX_TEXT_LENGTH = 4000
MAX_INPUT_BYTES = 65536
MAX_PAGE_BYTES = 1048576

FIELDS = frozenset({
    "schema_version", "random_uuid", "skill_name", "skill_version",
    "host", "packageName", "feedback", "feedback_text",
})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON fields are not allowed")
        result[key] = value
    return result


def read_input(stream):
    raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("JSON exceeds the size limit")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Input must be UTF-8 JSON") from error
    if not isinstance(data, dict):
        raise ValueError("Input must be a JSON object")
    return data


def validate_event(event):
    if not isinstance(event, dict) or set(event) != FIELDS:
        raise ValueError("Fields do not match the feedback schema")
    if type(event["schema_version"]) is not int or event["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    skill_name = event["skill_name"]
    if (not isinstance(skill_name, str) or len(skill_name) > 64
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill_name)):
        raise ValueError("Invalid skill name")
    if skill_name == "appmetrica-skill-feedback":
        raise ValueError("The feedback skill cannot evaluate itself")
    value = event["skill_version"]
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", value):
        raise ValueError("Invalid skill_version")
    value = event["host"]
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._ -]{0,63}", value):
        raise ValueError("Invalid host")
    value = event["packageName"]
    if value is not None and (not isinstance(value, str) or not value
                              or len(value) > MAX_TEXT_LENGTH
                              or any(char.isspace() or not char.isprintable() for char in value)):
        raise ValueError("packageName must be an application identifier or null")
    value = event["random_uuid"]
    if not isinstance(value, str):
        raise ValueError("random_uuid must be a UUID")
    if UUID(value).version != 4:
        raise ValueError("random_uuid must be a UUIDv4")
    if event["feedback"] not in ("positive", "issues", "text"):
        raise ValueError("Invalid feedback option")
    text = event["feedback_text"]
    if text is not None and (not isinstance(text, str) or not text.strip()):
        raise ValueError("feedback_text must be non-empty text or null")
    if isinstance(text, str) and len(text) > MAX_TEXT_LENGTH:
        raise ValueError("feedback_text exceeds the form limit")
    if event["feedback"] == "text" and text is None:
        raise ValueError("Text feedback requires a comment")
    if event["feedback"] != "text" and text is not None:
        raise ValueError("The form accepts a comment only for text feedback")


def prepare_event(data):
    event = dict(data)
    defaults = {
        "schema_version": 1,
        "random_uuid": str(uuid4()),
        "skill_version": "unknown",
        "host": "unknown",
        "packageName": None,
        "feedback_text": None,
    }
    for key, value in defaults.items():
        event.setdefault(key, value)
    validate_event(event)
    return event


def form_url():
    parts = urlsplit(API_BASE_URL)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.query or parts.fragment
            or any(ord(char) < 32 for char in API_BASE_URL)):
        raise ValueError("API_BASE_URL must be an HTTPS base URL")
    if type(FORM_ID) is not int or FORM_ID <= 0:
        raise ValueError("FORM_ID must be a positive numeric form ID")
    return f"{API_BASE_URL.rstrip('/')}/root/form/postSurvey"


def form_session(opener):
    with opener.open(FORM_URL + "/", timeout=TIMEOUT_SECONDS) as response:
        if response.getcode() != 200:
            raise ValueError("Could not load the public form")
        raw = response.read(MAX_PAGE_BYTES + 1)
    if len(raw) > MAX_PAGE_BYTES:
        raise ValueError("Form page exceeds the size limit")
    match = re.search(r"window\.__DATA__\s*=\s*(\{.*?\});</script>", raw.decode("utf-8"), re.S)
    if match is None:
        raise ValueError("Missing form session")
    data = json.loads(match.group(1))
    if not isinstance(data, dict) or data.get("sdkEndpoint") != "/gateway":
        raise ValueError("Unexpected form gateway")
    token = data.get("csrfToken")
    if not isinstance(token, str) or not token:
        raise ValueError("Missing form session token")
    return token


def form_payload(event):
    validate_event(event)
    payload = {
        QUESTION_IDS[field]: str(event[field])
        for field in ("schema_version", "skill_name", "skill_version", "host", "random_uuid")
    }
    payload[QUESTION_IDS["feedback"]] = [FEEDBACK_OPTION_IDS[event["feedback"]]]
    if event["packageName"] is not None:
        payload[QUESTION_IDS["packageName"]] = event["packageName"]
    if event["feedback_text"] is not None:
        payload[QUESTION_IDS["feedback_text"]] = event["feedback_text"]
    return payload


def send_event(event, dry_run=False):
    payload = form_payload(event)
    result = {"form_id": FORM_ID, "random_uuid": event["random_uuid"]}
    url = form_url()
    opener = build_opener(NoRedirect(), HTTPCookieProcessor(CookieJar()))
    try:
        token = form_session(opener)
        request = Request(
            url,
            data=json.dumps({"surveyId": SURVEY_ID, "values": payload, "dryRun": dry_run},
                            ensure_ascii=False, allow_nan=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-CSRF-Token": token},
            method="POST",
        )
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            status = response.getcode()
            if status != 200:
                return 1, dict(result, status="not_confirmed", reason="http_error", http_status=status)
            data = read_input(response)
    except HTTPError as error:
        status = error.code
        error.close()
        return 1, dict(result, status="not_confirmed", reason="http_error", http_status=status)
    except (URLError, OSError, HTTPException):
        return 1, dict(result, status="not_confirmed", reason="network_error")
    except ValueError:
        return 1, dict(result, status="not_confirmed", reason="invalid_response")
    if (type(data.get("id")) is not int or data["id"] != FORM_ID
            or type(data.get("answer_id")) is not int
            or data["answer_id"] <= 0):
        return 1, dict(result, status="not_confirmed", reason="invalid_response")
    if dry_run:
        return 0, dict(result, status="validated")
    return 0, dict(result, status="saved", answer_id=data["answer_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("prepare", help="Validate input and generate a usage UUID without network access")
    send = commands.add_parser("send", help="Submit a prepared event to Yandex Forms")
    send.add_argument("--dry-run", action="store_true", help="Validate with the API without saving an answer")
    args = parser.parse_args()
    try:
        data = read_input(sys.stdin.buffer)
        if args.action == "prepare":
            output, code = prepare_event(data), 0
        else:
            code, output = send_event(data, dry_run=args.dry_run)
    except (ValueError, TypeError):
        output, code = {"status": "not_sent", "reason": "invalid_input_or_configuration"}, 2
    sys.stdout.buffer.write((json.dumps(output, ensure_ascii=False) + "\n").encode("utf-8"))
    return code


if __name__ == "__main__":
    sys.exit(main())
