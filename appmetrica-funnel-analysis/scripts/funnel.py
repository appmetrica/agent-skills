#!/usr/bin/env python3
"""Build an AppMetrica event funnel from Logs API and Reporting API data."""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


LOGS_URL = "https://api.appmetrica.yandex.com/logs/v1/export/events.json"
SESSION_STARTS_URL = "https://api.appmetrica.yandex.com/logs/v1/export/sessions_starts.json"
ECOMMERCE_URL = "https://api.appmetrica.yandex.com/logs/v1/export/ecommerce_events.json"
REPORT_URL = "https://api.appmetrica.yandex.com/stat/v1/data"
EVENT_BASE_FIELDS = (
    "event_datetime,event_name,event_timestamp,session_id,"
    "installation_id,appmetrica_device_id"
)
LOG_FIELDS = f"{EVENT_BASE_FIELDS},event_json"
REPORT_DIMENSIONS = (
    "ym:ce2:device,ym:ce2:session,ym:ce2:sessionType,"
    "ym:ce2:eventLabel,ym:ce2:dateTime"
)
SOURCE_ALIASES = {"event": "event", "session_start": "session_start", "ecommerce": "ecommerce"}
SOURCE_REPORTING = {
    "event": {
        "dimensions": REPORT_DIMENSIONS,
        "metric": "ym:ce2:allEvents",
        "label_dimension": "ym:ce2:eventLabel",
    },
    "ecommerce": {
        "dimensions": (
            "ym:ec2:device,ym:ec2:session,ym:ec2:sessionType,"
            "ym:ec2:ecomType,ym:ec2:dateTime"
        ),
        "metric": "ym:ec2:ecomEvents",
        "label_dimension": "ym:ec2:ecomType",
    },
}
MIN_COMPLETENESS_RATIO = 0.995


class FunnelError(RuntimeError):
    pass


class SampledDataError(FunnelError):
    pass


class ClassificationError(FunnelError):
    pass


@dataclass(frozen=True)
class Event:
    device_id: str
    installation_id: str
    session_id: str
    timestamp: int
    name: str
    params: dict[str, Any]
    ordinal: int
    session_type: str | None = None
    source: str = "event"
    report_datetime: str | None = None

    @property
    def utc_second(self) -> str:
        return datetime.fromtimestamp(self.timestamp, tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    @property
    def classification_key(self) -> tuple[str, str, str, str]:
        return (
            self.source,
            self.device_id,
            self.name,
            self.report_datetime or self.utc_second,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--events-json")
    parser.add_argument("--classification-json")
    parser.add_argument("--segment-classification-json")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--max-wait-seconds", type=float, default=900.0)
    parser.add_argument("--page-size", type=int, default=10000)
    parser.add_argument("--timeout", type=float, default=300.0)
    return parser.parse_args()


def mask(text: str, token: str) -> str:
    masked = text.replace(token, "***") if token else text
    return re.sub(r"(?:y[01]_|t[01]_|AQAD-)[A-Za-z0-9._~+/=-]+", "***", masked)


def load_json(path: str | Path) -> Any:
    with Path(path).open(encoding="utf-8") as source:
        return json.load(source)


def validate_config(config: dict[str, Any]) -> None:
    required = {
        "app_id",
        "date_from",
        "date_to",
        "timezone",
        "metric",
        "session_scope",
        "allow_intermediate_events",
        "window_seconds",
        "segment_filter",
        "steps",
    }
    missing = sorted(required - set(config))
    if missing:
        raise FunnelError(f"Missing config fields: {', '.join(missing)}")
    if config["metric"] not in {"users", "devices"}:
        raise FunnelError("metric must be users or devices")
    try:
        ZoneInfo(str(config["timezone"]))
    except ZoneInfoNotFoundError:
        raise FunnelError("timezone must be a valid IANA timezone name") from None
    if config["session_scope"] not in {"one", "any"}:
        raise FunnelError("session_scope must be one or any")
    if not isinstance(config["allow_intermediate_events"], bool):
        raise FunnelError("allow_intermediate_events must be boolean")
    if config["window_seconds"] is not None and (
        not isinstance(config["window_seconds"], int) or config["window_seconds"] <= 0
    ):
        raise FunnelError("window_seconds must be null or a positive integer")
    steps = config["steps"]
    if not isinstance(steps, list) or not 2 <= len(steps) <= 10:
        raise FunnelError("steps must contain from 2 to 10 items")
    for index, step in enumerate(steps, start=1):
        if not step.get("name") or not isinstance(step.get("any_of"), list) or not step["any_of"]:
            raise FunnelError(f"step {index} needs name and non-empty any_of")
        for condition in step["any_of"]:
            if not condition.get("event"):
                raise FunnelError(f"step {index} contains an event without a name")
            source = condition.get("source", "event")
            if source not in SOURCE_ALIASES:
                raise FunnelError(f"step {index} contains unsupported source: {source}")
            if source != "event" and condition.get("params"):
                raise FunnelError(
                    f"step {index}: parameter filters are currently supported only for event source"
                )
            for rule in condition.get("params", []):
                if not rule.get("path"):
                    raise FunnelError(f"step {index} contains a parameter without path")
                operator = rule.get("op", "eq")
                if operator not in {"eq", "neq", "contains", "exists", "in", "gt", "gte", "lt", "lte"}:
                    raise FunnelError(f"step {index} contains unsupported operator: {operator}")
                if operator == "exists" and not isinstance(rule.get("value"), bool):
                    raise FunnelError("exists operator requires a boolean value")


def parse_params(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    try:
        parsed = json.loads(str(value))
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def parse_events(payload: Any) -> list[Event]:
    rows = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise FunnelError("events JSON must be a list or an object with data[]")
    events: list[Event] = []
    for ordinal, row in enumerate(rows):
        try:
            events.append(
                Event(
                    device_id=str(row["appmetrica_device_id"]),
                    installation_id=str(row.get("installation_id", "")),
                    session_id=str(row["session_id"]),
                    timestamp=int(row["event_timestamp"]),
                    name=str(row["event_name"]),
                    params=parse_params(row.get("event_json")),
                    ordinal=ordinal,
                    session_type=row.get("session_type"),
                    source=str(row.get("source", "event")),
                    report_datetime=row.get("event_datetime"),
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            raise FunnelError(f"Invalid event row {ordinal}: {error}") from None
    return events


def request_json(url: str, token: str, timeout: float) -> tuple[int, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"OAuth {token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8-sig")
            if not body:
                payload: Any = {}
            else:
                try:
                    payload = json.loads(body)
                except json.JSONDecodeError:
                    payload = body
            return response.status, payload
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")[:500]
        raise FunnelError(f"AppMetrica HTTP {error.code}: {mask(body, token)}") from None
    except urllib.error.URLError as error:
        raise FunnelError(f"AppMetrica network error: {mask(str(error.reason), token)}") from None
    except TimeoutError:
        raise FunnelError(
            "AppMetrica response download timed out; increase --timeout or split the period"
        ) from None


def normalize_logs_range(value: str, end: bool) -> str:
    if len(value) == 10:
        return value + (" 23:59:59" if end else " 00:00:00")
    return value


def fetch_logs(
    config: dict[str, Any], token: str, poll_seconds: float, max_wait: float, timeout: float
) -> list[Event]:
    query = urllib.parse.urlencode(
        {
            "application_id": config["app_id"],
            "date_since": normalize_logs_range(config["date_from"], False),
            "date_until": normalize_logs_range(config["date_to"], True),
            "date_dimension": "default",
            "fields": LOG_FIELDS,
            "skip_unavailable_shards": "false",
        }
    )
    url = f"{LOGS_URL}?{query}"
    deadline = time.monotonic() + max_wait
    while True:
        status, payload = request_json(url, token, timeout)
        if status == 200:
            return parse_events(payload)
        if status != 202:
            raise FunnelError(f"Unexpected Logs API status: {status}")
        if time.monotonic() >= deadline:
            raise FunnelError("Logs API preparation timed out")
        time.sleep(min(poll_seconds, max(0.0, deadline - time.monotonic())))


def fetch_log_payload(
    config: dict[str, Any],
    token: str,
    url_base: str,
    fields: str,
    filters: dict[str, str],
    poll_seconds: float,
    max_wait: float,
    timeout: float,
) -> Any:
    query = urllib.parse.urlencode(
        {
            "application_id": config["app_id"],
            "date_since": normalize_logs_range(config["date_from"], False),
            "date_until": normalize_logs_range(config["date_to"], True),
            "date_dimension": "default",
            "fields": fields,
            "skip_unavailable_shards": "false",
            **filters,
        }
    )
    url = f"{url_base}?{query}"
    deadline = time.monotonic() + max_wait
    while True:
        status, payload = request_json(url, token, timeout)
        if status == 200:
            return payload
        if status != 202:
            raise FunnelError(f"Unexpected Logs API status: {status}")
        if time.monotonic() >= deadline:
            raise FunnelError("Logs API preparation timed out")
        time.sleep(min(poll_seconds, max(0.0, deadline - time.monotonic())))


def log_day_chunks(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Split a Logs request into non-overlapping local calendar-day chunks."""
    start = parse_report_boundary(
        str(config["date_from"]), False, str(config["timezone"])
    )
    end = parse_report_boundary(
        str(config["date_to"]), True, str(config["timezone"])
    )
    chunks: list[dict[str, Any]] = []
    chunk_start = start
    while chunk_start < end:
        next_midnight = (chunk_start + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        chunk_end = min(next_midnight, end)
        chunk = dict(config)
        chunk["date_from"] = chunk_start.strftime("%Y-%m-%d %H:%M:%S")
        chunk["date_to"] = (chunk_end - timedelta(seconds=1)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        chunks.append(chunk)
        chunk_start = chunk_end
    return chunks


def fetch_log_payload_chunked(
    config: dict[str, Any],
    token: str,
    url_base: str,
    fields: str,
    filters: dict[str, str],
    poll_seconds: float,
    max_wait: float,
    timeout: float,
    label: str,
) -> Any:
    rows: list[dict[str, Any]] = []
    for chunk in log_day_chunks(config):
        print(
            f"Logs API: {label} {str(chunk['date_from'])[:10]}",
            file=sys.stderr,
            flush=True,
        )
        payload = fetch_log_payload(
            chunk,
            token,
            url_base,
            fields,
            filters,
            poll_seconds,
            max_wait,
            timeout,
        )
        rows.extend(payload_rows(payload, label))
    return {"data": rows}


def payload_rows(payload: Any, label: str) -> list[dict[str, Any]]:
    rows = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise FunnelError(f"{label} JSON must be a list or an object with data[]")
    return rows


def parse_session_starts(payload: Any, ordinal_start: int = 0) -> list[Event]:
    events: list[Event] = []
    for index, row in enumerate(payload_rows(payload, "session starts")):
        try:
            events.append(
                Event(
                    device_id=str(row["appmetrica_device_id"]),
                    installation_id="",
                    session_id=str(row["session_id"]),
                    timestamp=int(row["session_start_timestamp"]),
                    name="start",
                    params={},
                    ordinal=ordinal_start + index,
                    session_type="foreground",
                    source="session_start",
                    report_datetime=row.get("session_start_datetime"),
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            raise FunnelError(f"Invalid session start row {index}: {error}") from None
    return events


def parse_ecommerce(payload: Any, ordinal_start: int = 0) -> list[Event]:
    events: list[Event] = []
    for index, row in enumerate(payload_rows(payload, "ecommerce")):
        try:
            events.append(
                Event(
                    device_id=str(row["appmetrica_device_id"]),
                    installation_id=str(row.get("installation_id", "")),
                    session_id=str(row["session_id"]),
                    timestamp=int(row["event_timestamp"]),
                    name=str(row["ecom_type"]),
                    params=parse_params(row.get("event_json")),
                    ordinal=ordinal_start + index,
                    source="ecommerce",
                    report_datetime=row.get("event_datetime"),
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            raise FunnelError(f"Invalid ecommerce row {index}: {error}") from None
    return events


def conditions_by_source(config: dict[str, Any]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = defaultdict(set)
    for step in config["steps"]:
        for condition in step["any_of"]:
            result[str(condition.get("source", "event"))].add(str(condition["event"]))
    return result


def event_fields_for_name(config: dict[str, Any], name: str) -> str:
    needs_params = any(
        condition.get("source", "event") == "event"
        and condition.get("event") == name
        and bool(condition.get("params"))
        for step in config["steps"]
        for condition in step["any_of"]
    )
    return f"{EVENT_BASE_FIELDS},event_json" if needs_params else EVENT_BASE_FIELDS


def fetch_required_logs(
    config: dict[str, Any],
    token: str,
    poll_seconds: float,
    max_wait: float,
    timeout: float,
) -> list[Event]:
    required = conditions_by_source(config)
    events: list[Event] = []
    # Foreground ("users") is determined by membership in a real active
    # session. Fetch starts even when they are not a funnel step. Include the
    # previous day so events just after midnight can be linked to a session
    # that began before the report boundary.
    if "session_start" in required or config["metric"] == "users":
        print("Logs API: preparing session starts", file=sys.stderr, flush=True)
        session_config = dict(config)
        if config["metric"] == "users":
            period_start = parse_report_boundary(
                str(config["date_from"]), False, str(config["timezone"])
            )
            session_config["date_from"] = (period_start - timedelta(days=1)).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        payload = fetch_log_payload_chunked(
            session_config,
            token,
            SESSION_STARTS_URL,
            "session_id,session_start_datetime,session_start_timestamp,appmetrica_device_id",
            {},
            poll_seconds,
            max_wait,
            timeout,
            "session starts",
        )
        events.extend(parse_session_starts(payload, len(events)))
    for name in sorted(required.get("event", set())):
        print(f"Logs API: preparing event {name}", file=sys.stderr, flush=True)
        payload = fetch_log_payload_chunked(
            config,
            token,
            LOGS_URL,
            event_fields_for_name(config, name),
            {"event_name": name},
            poll_seconds,
            max_wait,
            timeout,
            f"event {name}",
        )
        parsed = parse_events(payload)
        ordinal_start = len(events)
        events.extend(
            replace(event, ordinal=ordinal_start + index)
            for index, event in enumerate(parsed)
        )
    for name in sorted(required.get("ecommerce", set())):
        print(f"Logs API: preparing ecommerce {name}", file=sys.stderr, flush=True)
        payload = fetch_log_payload_chunked(
            config,
            token,
            ECOMMERCE_URL,
            "ecom_type,event_datetime,event_timestamp,session_id,installation_id,appmetrica_device_id",
            {"ecom_type": name},
            poll_seconds,
            max_wait,
            timeout,
            f"ecommerce {name}",
        )
        events.extend(parse_ecommerce(payload, len(events)))
    return events


def classify_from_session_starts(
    config: dict[str, Any], events: list[Event]
) -> tuple[list[Event], dict[str, int]]:
    """Classify custom and E-commerce rows from foreground session starts."""
    required = conditions_by_source(config)
    period_start = int(
        parse_report_boundary(
            str(config["date_from"]), False, str(config["timezone"])
        ).timestamp()
    )
    period_end = int(
        parse_report_boundary(
            str(config["date_to"]), True, str(config["timezone"])
        ).timestamp()
    )
    starts_by_key: dict[tuple[str, str], list[int]] = defaultdict(list)
    for event in events:
        if event.source == "session_start":
            starts_by_key[(event.device_id, event.session_id)].append(event.timestamp)
    for timestamps in starts_by_key.values():
        timestamps.sort()

    output: list[Event] = []
    foreground = 0
    background = 0
    for event in events:
        if event.source == "session_start":
            if (
                "session_start" in required
                and period_start <= event.timestamp < period_end
            ):
                output.append(replace(event, session_type="foreground"))
            continue
        start_times = starts_by_key.get((event.device_id, event.session_id), [])
        is_foreground = any(start <= event.timestamp for start in start_times)
        session_type = "foreground" if is_foreground else "background"
        foreground += int(is_foreground)
        background += int(not is_foreground)
        output.append(replace(event, session_type=session_type))
    return output, {
        "session_rows": sum(len(value) for value in starts_by_key.values()),
        "session_keys": len(starts_by_key),
        "session_classified_foreground": foreground,
        "session_classified_background": background,
    }


def dimension_value(value: Any) -> str:
    if isinstance(value, dict):
        raw = value.get("name", value.get("id", ""))
        return str(raw)
    return str(value)


def validate_completeness_ratio(
    source: str, name: str, raw_devices: int, reporting_devices: int
) -> float:
    ratio = 1.0 if reporting_devices == 0 else raw_devices / reporting_devices
    if reporting_devices and ratio < MIN_COMPLETENESS_RATIO:
        raise FunnelError(
            "Logs API export appears incomplete for "
            f"{source}:{name}: raw_devices={raw_devices}, "
            f"reporting_devices={reporting_devices}, ratio={ratio:.4f}. "
            "Retry closed daily chunks before calculating the funnel."
        )
    return ratio


def validate_event_completeness(
    config: dict[str, Any],
    events: list[Event],
    token: str,
    timeout: float,
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for name in sorted(conditions_by_source(config).get("event", set())):
        selected = [
            event
            for event in events
            if event.source == "event"
            and event.name == name
            and (
                config["metric"] != "users"
                or event.session_type == "foreground"
            )
        ]
        raw_devices = len({event.device_id for event in selected})
        escaped = name.replace("\\", "\\\\").replace("'", "\\'")
        filters = f"ym:ce2:eventLabel=='{escaped}'"
        if config["metric"] == "users":
            filters += " AND ym:ce2:sessionType=='foreground'"
        params = {
            "id": config["app_id"],
            "date1": str(config["date_from"])[:10],
            "date2": str(config["date_to"])[:10],
            "metrics": "ym:ce2:devices",
            "filters": filters,
            "timezone": config["timezone"],
            "lang": "en",
            "limit": 1,
        }
        _, payload = request_json(
            f"{REPORT_URL}?{urllib.parse.urlencode(params)}", token, timeout
        )
        if payload.get("sampled"):
            raise SampledDataError(
                f"Reporting completeness check is sampled for event:{name}"
            )
        rows = payload.get("data", [])
        reporting_devices = int(rows[0].get("metrics", [0])[0]) if rows else 0
        ratio = validate_completeness_ratio(
            "event", name, raw_devices, reporting_devices
        )
        checks.append(
            {
                "source": "event",
                "name": name,
                "raw_devices": raw_devices,
                "reporting_devices": reporting_devices,
                "ratio": ratio,
            }
        )
    return checks


def fetch_classification(
    config: dict[str, Any],
    token: str,
    page_size: int,
    timeout: float,
    filters: str = "",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 1
    sampled = False
    sample_share = 1.0
    while True:
        params = {
            "id": config["app_id"],
            "date1": str(config["date_from"])[:10],
            "date2": str(config["date_to"])[:10],
            "dimensions": REPORT_DIMENSIONS,
            "metrics": "ym:ce2:allEvents",
            "timezone": config["timezone"],
            "include_undefined": "true",
            "limit": page_size,
            "offset": offset,
        }
        if filters:
            params["filters"] = filters
        _, payload = request_json(f"{REPORT_URL}?{urllib.parse.urlencode(params)}", token, timeout)
        sampled = sampled or bool(payload.get("sampled"))
        sample_share = min(sample_share, float(payload.get("sample_share", 1.0)))
        page = payload.get("data", [])
        if not isinstance(page, list):
            raise FunnelError("Reporting API response has no data[]")
        for row in page:
            dimensions = row.get("dimensions", [])
            if len(dimensions) != 5:
                raise FunnelError("Reporting API returned an unexpected dimension count")
            metrics = row.get("metrics", [1])
            rows.append(
                {
                    "appmetrica_device_id": dimension_value(dimensions[0]),
                    "session_id": dimension_value(dimensions[1]),
                    "session_type": dimension_value(dimensions[2]),
                    "event_name": dimension_value(dimensions[3]),
                    "event_datetime": dimension_value(dimensions[4]),
                    "count": int(metrics[0] if metrics else 1),
                }
            )
        total_rows = int(payload.get("total_rows", len(rows)))
        rounded = bool(payload.get("total_rows_rounded"))
        if not page or len(page) < page_size or (not rounded and len(rows) >= total_rows):
            break
        offset += len(page)
    if sampled:
        raise SampledDataError(
            f"Reporting API sampled the data (sample_share={sample_share:g})"
        )
    return rows, {"sampled": False, "sample_share": sample_share, "rows": len(rows)}


def parse_report_boundary(value: str, end: bool, timezone_name: str) -> datetime:
    report_timezone = ZoneInfo(timezone_name)
    if len(value) == 10:
        parsed = datetime.fromisoformat(value).replace(tzinfo=report_timezone)
        return parsed + timedelta(days=1) if end else parsed
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=report_timezone)
    parsed = parsed.astimezone(report_timezone)
    return parsed + timedelta(seconds=1) if end else parsed


def reporting_filter(dimension: str, name: str, start: datetime, end: datetime) -> str:
    start_text = start.strftime("%Y-%m-%d %H:%M:%S")
    end_text = end.strftime("%Y-%m-%d %H:%M:%S")
    escaped = name.replace("\\", "\\\\").replace("'", "\\'")
    prefix = dimension.split(":", 2)[:2]
    datetime_dimension = ":".join(prefix + ["dateTime"])
    return (
        f"{dimension}=='{escaped}' AND "
        f"{datetime_dimension}>='{start_text}' AND {datetime_dimension}<'{end_text}'"
    )


def fetch_source_classification(
    config: dict[str, Any],
    token: str,
    source: str,
    names: Iterable[str],
    page_size: int,
    timeout: float,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if source not in SOURCE_REPORTING:
        return [], {"sampled": False, "sample_share": 1.0, "rows": 0, "requests": 0}
    spec = SOURCE_REPORTING[source]
    period_start = parse_report_boundary(
        str(config["date_from"]), False, str(config["timezone"])
    )
    period_end = parse_report_boundary(
        str(config["date_to"]), True, str(config["timezone"])
    )
    rows: list[dict[str, Any]] = []
    sample_share = 1.0
    requests = 0
    for name in sorted(set(names)):
        print(
            f"Reporting API: classifying {source} {name} by hour",
            file=sys.stderr,
            flush=True,
        )
        chunk_start = period_start
        while chunk_start < period_end:
            chunk_end = min(chunk_start + timedelta(hours=1), period_end)
            offset = 1
            while True:
                params = {
                    "id": config["app_id"],
                    "date1": chunk_start.strftime("%Y-%m-%d"),
                    "date2": (chunk_end - timedelta(seconds=1)).strftime("%Y-%m-%d"),
                    "dimensions": spec["dimensions"],
                    "metrics": spec["metric"],
                    "filters": reporting_filter(
                        str(spec["label_dimension"]), name, chunk_start, chunk_end
                    ),
                    "timezone": config["timezone"],
                    "lang": "en",
                    "include_undefined": "true",
                    "limit": page_size,
                    "offset": offset,
                }
                _, payload = request_json(
                    f"{REPORT_URL}?{urllib.parse.urlencode(params)}", token, timeout
                )
                requests += 1
                if payload.get("sampled"):
                    raise SampledDataError(
                        "Reporting API sampled hourly classification "
                        f"for {source}:{name} (sample_share={payload.get('sample_share')})"
                    )
                sample_share = min(sample_share, float(payload.get("sample_share", 1.0)))
                page = payload.get("data", [])
                if not isinstance(page, list):
                    raise FunnelError("Reporting API response has no data[]")
                for row in page:
                    dimensions = row.get("dimensions", [])
                    if len(dimensions) != 5:
                        raise FunnelError(
                            "Reporting API returned an unexpected dimension count"
                        )
                    metrics = row.get("metrics", [1])
                    rows.append(
                        {
                            "source": source,
                            "appmetrica_device_id": dimension_value(dimensions[0]),
                            "session_id": dimension_value(dimensions[1]),
                            "session_type": dimension_value(dimensions[2]),
                            # Some system dimensions return a localized display label
                            # (for example, "Completing a purchase") rather than the
                            # filter value. One request handles one canonical name.
                            "event_name": name,
                            "event_datetime": dimension_value(dimensions[4]),
                            "count": int(metrics[0] if metrics else 1),
                        }
                    )
                total_rows = int(payload.get("total_rows", len(page)))
                rounded = bool(payload.get("total_rows_rounded"))
                if not page or len(page) < page_size or (
                    not rounded and offset - 1 + len(page) >= total_rows
                ):
                    break
                offset += len(page)
            chunk_start = chunk_end
    return rows, {
        "sampled": False,
        "sample_share": sample_share,
        "rows": len(rows),
        "requests": requests,
    }


def classification_counters(
    payload: Any,
) -> dict[tuple[str, str, str, str], Counter[str]]:
    rows = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise FunnelError("classification JSON must be a list or an object with data[]")
    counters: dict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
    for index, row in enumerate(rows):
        session_type = str(row.get("session_type", ""))
        if session_type not in {"foreground", "background"}:
            raise FunnelError(f"Invalid session_type in classification row {index}")
        key = (
            str(row.get("source", "event")),
            str(row["appmetrica_device_id"]),
            str(row["event_name"]),
            str(row["event_datetime"]),
        )
        counters[key][session_type] += int(row.get("count", 1))
    return counters


def apply_classification(
    events: list[Event], payload: Any
) -> tuple[list[Event], dict[str, int]]:
    expected = classification_counters(payload)
    grouped: dict[tuple[str, str, str, str], list[Event]] = defaultdict(list)
    for event in events:
        grouped[event.classification_key].append(event)

    output: list[Event] = []
    ambiguous = 0
    missing = 0
    count_mismatch = 0
    collapsed = 0
    by_source: dict[str, Counter[str]] = defaultdict(Counter)
    for key, raw_events in grouped.items():
        installations = {event.installation_id for event in raw_events}
        if len(installations) > 1:
            ambiguous += len(raw_events)
            by_source[key[0]]["ambiguous"] += len(raw_events)
            continue
        counts = expected.get(key)
        if not counts:
            missing += len(raw_events)
            by_source[key[0]]["missing"] += len(raw_events)
            continue
        foreground = counts["foreground"]
        background = counts["background"]
        if foreground and background:
            ambiguous += len(raw_events)
            by_source[key[0]]["ambiguous"] += len(raw_events)
            continue
        expected_count = foreground + background
        session_type = "foreground" if foreground else "background"
        if key[0] == "ecommerce":
            output.append(replace(raw_events[0], session_type=session_type))
            collapsed += max(0, len(raw_events) - 1)
            by_source[key[0]]["collapsed"] += max(0, len(raw_events) - 1)
            continue
        if expected_count != len(raw_events):
            difference = abs(expected_count - len(raw_events)) or 1
            count_mismatch += difference
            by_source[key[0]]["count_mismatch"] += difference
            continue
        output.extend(replace(event, session_type=session_type) for event in raw_events)

    extra = 0
    for key, counts in expected.items():
        if key not in grouped:
            difference = sum(counts.values())
            extra += difference
            by_source[key[0]]["count_mismatch"] += difference
    count_mismatch += extra

    if ambiguous or count_mismatch or missing:
        raise ClassificationError(
            "Unable to classify raw events exactly: "
            f"ambiguous={ambiguous}, missing={missing}, count_mismatch={count_mismatch}, "
            f"by_source={dict(by_source)}"
        )
    return output, {
        "classification_ambiguities": ambiguous,
        "classification_missing": missing,
        "classification_count_mismatch": count_mismatch,
        "classification_collapsed_rows": collapsed,
    }


def apply_segment_mask(events: list[Event], payload: Any) -> tuple[list[Event], dict[str, int]]:
    mask = classification_counters(payload)
    available: Counter[tuple[tuple[str, str, str, str], str]] = Counter(
        (event.classification_key, str(event.session_type)) for event in events
    )
    included: set[tuple[tuple[str, str, str, str], str]] = set()
    partial = 0
    extra = 0
    for key, counts in mask.items():
        for session_type, count in counts.items():
            composite = (key, session_type)
            baseline_count = available.get(composite, 0)
            if not baseline_count:
                extra += count
            elif count == baseline_count:
                included.add(composite)
            else:
                partial += abs(baseline_count - count) or 1
    if partial or extra:
        raise ClassificationError(
            "Segment mask cannot be applied exactly: "
            f"partial_keys={partial}, extra_rows={extra}"
        )
    return [
        event
        for event in events
        if (event.classification_key, str(event.session_type)) in included
    ], {"segment_partial_keys": partial, "segment_extra_rows": extra}


def get_path(params: dict[str, Any], path: str) -> tuple[bool, Any]:
    current: Any = params
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return False, None
        current = current[part]
    return True, current


def compare(actual: Any, operator: str, expected: Any, exists: bool) -> bool:
    if operator == "exists":
        return exists is bool(expected)
    if not exists:
        return False
    if operator == "eq":
        return actual == expected
    if operator == "neq":
        return actual != expected
    if operator == "contains":
        try:
            return expected in actual
        except TypeError:
            return False
    if operator == "in":
        return actual in expected if isinstance(expected, list) else False
    if operator in {"gt", "gte", "lt", "lte"}:
        try:
            left, right = float(actual), float(expected)
        except (TypeError, ValueError):
            return False
        return {
            "gt": left > right,
            "gte": left >= right,
            "lt": left < right,
            "lte": left <= right,
        }[operator]
    raise FunnelError(f"Unsupported parameter operator: {operator}")


def matches(event: Event, step: dict[str, Any]) -> bool:
    for condition in step["any_of"]:
        if event.source != condition.get("source", "event"):
            continue
        if event.name != condition["event"]:
            continue
        checks = []
        for rule in condition.get("params", []):
            exists, actual = get_path(event.params, str(rule["path"]))
            checks.append(compare(actual, str(rule.get("op", "eq")), rule.get("value"), exists))
        if all(checks):
            return True
    return False


def validate_order_precision(
    events: Iterable[Event], steps: list[dict[str, Any]], allow_intermediate: bool
) -> int:
    by_second: dict[int, list[Event]] = defaultdict(list)
    for event in events:
        by_second[event.timestamp].append(event)
    ambiguous = 0
    for same_second_events in by_second.values():
        if len(same_second_events) < 2:
            continue
        positions = {
            index
            for event in same_second_events
            for index, step in enumerate(steps)
            if matches(event, step)
        }
        if (allow_intermediate and len(positions) > 1) or (
            not allow_intermediate and positions
        ):
            ambiguous += 1
    if ambiguous and not allow_intermediate:
        raise FunnelError(
            "Exact event order is unknown inside one-second groups: "
            f"ambiguous_groups={ambiguous}"
        )
    return ambiguous


def max_reached(
    events: Iterable[Event],
    steps: list[dict[str, Any]],
    window: int | None,
    allow_intermediate: bool,
    tie_policy: str = "ordinal",
) -> int:
    def step_rank(event: Event) -> int:
        positions = [index for index, step in enumerate(steps) if matches(event, step)]
        if not positions:
            return len(steps)
        return min(positions)

    if tie_policy == "optimistic":
        ordered = sorted(
            events, key=lambda event: (event.timestamp, step_rank(event), event.ordinal)
        )
    elif tie_policy == "conservative":
        ordered = sorted(
            events, key=lambda event: (event.timestamp, -step_rank(event), event.ordinal)
        )
    else:
        ordered = sorted(events, key=lambda event: (event.timestamp, event.ordinal))
    candidates: list[int | None] = [None] * len(steps)
    reached = -1
    for event in ordered:
        if allow_intermediate:
            for index in range(len(steps) - 1, 0, -1):
                start = candidates[index - 1]
                if (
                    start is not None
                    and (window is None or event.timestamp - start <= window)
                    and matches(event, steps[index])
                ):
                    candidates[index] = max(candidates[index] or start, start)
                    reached = max(reached, index)
            if matches(event, steps[0]):
                candidates[0] = max(candidates[0] or event.timestamp, event.timestamp)
                reached = max(reached, 0)
        else:
            advanced: list[int | None] = [None] * len(steps)
            for index in range(1, len(steps)):
                start = candidates[index - 1]
                if (
                    start is not None
                    and (window is None or event.timestamp - start <= window)
                    and matches(event, steps[index])
                ):
                    advanced[index] = max(advanced[index] or start, start)
                    reached = max(reached, index)
            if matches(event, steps[0]):
                advanced[0] = event.timestamp
                reached = max(reached, 0)
            candidates = advanced
    return reached


def calculate(config: dict[str, Any], events: list[Event]) -> dict[str, Any]:
    if config["metric"] == "users":
        events = [event for event in events if event.session_type == "foreground"]
    scopes: dict[tuple[str, ...], list[Event]] = defaultdict(list)
    for event in events:
        if config["session_scope"] == "one":
            key = (
                event.device_id,
                event.installation_id,
                event.session_id,
                event.session_type or "unknown",
            )
        else:
            key = (event.device_id,)
        scopes[key].append(event)

    device_reach: dict[str, int] = defaultdict(lambda: -1)
    device_reach_upper: dict[str, int] = defaultdict(lambda: -1)
    ambiguous_groups = 0
    for scope, scoped_events in scopes.items():
        ambiguous = validate_order_precision(
            scoped_events, config["steps"], config["allow_intermediate_events"]
        )
        ambiguous_groups += ambiguous
        reached = max_reached(
            scoped_events,
            config["steps"],
            config["window_seconds"],
            config["allow_intermediate_events"],
            "conservative" if ambiguous else "ordinal",
        )
        reached_upper = max_reached(
            scoped_events,
            config["steps"],
            config["window_seconds"],
            config["allow_intermediate_events"],
            "optimistic" if ambiguous else "ordinal",
        )
        device_reach[scope[0]] = max(device_reach[scope[0]], reached)
        device_reach_upper[scope[0]] = max(
            device_reach_upper[scope[0]], reached_upper
        )

    counts = [sum(reach >= index for reach in device_reach.values()) for index in range(len(config["steps"]))]
    counts_upper = [
        sum(reach >= index for reach in device_reach_upper.values())
        for index in range(len(config["steps"]))
    ]
    rows = []
    for index, (step, count, count_upper) in enumerate(
        zip(config["steps"], counts, counts_upper), start=1
    ):
        previous = counts[index - 2] if index > 1 else count
        previous_upper = counts_upper[index - 2] if index > 1 else count_upper
        first = counts[0] if counts else 0
        first_upper = counts_upper[0] if counts_upper else 0
        relative_lower = (count / previous_upper) if previous_upper else None
        relative_upper = (count_upper / previous) if previous else None
        absolute_lower = (count / first_upper) if first_upper else None
        absolute_upper = (count_upper / first) if first else None
        drop_lower = max(0, previous - count_upper) if index > 1 else 0
        drop_upper = max(0, previous_upper - count) if index > 1 else 0
        rows.append(
            {
                "step": index,
                "name": step["name"],
                "count": count,
                "count_upper": count_upper,
                "relative_conversion": relative_lower,
                "relative_conversion_upper": relative_upper,
                "absolute_conversion": absolute_lower,
                "absolute_conversion_upper": absolute_upper,
                "drop_count": drop_lower,
                "drop_count_upper": drop_upper,
                "drop_rate": (1 - relative_upper) if index > 1 and relative_upper is not None else None,
                "drop_rate_upper": (1 - relative_lower) if index > 1 and relative_lower is not None else None,
            }
        )
    transitions = rows[1:]
    largest_count = max(transitions, key=lambda row: row["drop_count"], default=None)
    if largest_count and largest_count["drop_count"] <= 0:
        largest_count = None
    rate_candidates = [row for row in transitions if row["drop_rate"] is not None]
    largest_rate = max(rate_candidates, key=lambda row: row["drop_rate"], default=None)
    if largest_rate and largest_rate["drop_rate"] <= 0:
        largest_rate = None
    return {
        "configuration": {
            key: config.get(key)
            for key in (
                "app_id",
                "date_from",
                "date_to",
                "timezone",
                "metric",
                "session_scope",
                "allow_intermediate_events",
                "window_seconds",
                "segment_filter",
            )
        },
        "steps": rows,
        "largest_drop_by_count_step": largest_count["step"] if largest_count else None,
        "largest_drop_by_rate_step": largest_rate["step"] if largest_rate else None,
        "warnings": {
            "same_second_groups": ambiguous_groups,
            "tie_policy": "conservative lower bound; count_upper is the optimistic bound",
        },
    }


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.2f}%"


def write_outputs(output_dir: Path, result: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "result.json").open("w", encoding="utf-8") as target:
        json.dump(result, target, ensure_ascii=False, indent=2)
        target.write("\n")

    with (output_dir / "funnel.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(
            target,
            fieldnames=(
                "step",
                "name",
                "count",
                "count_upper",
                "relative_conversion",
                "relative_conversion_upper",
                "absolute_conversion",
                "absolute_conversion_upper",
                "drop_count",
                "drop_count_upper",
                "drop_rate",
                "drop_rate_upper",
            ),
        )
        writer.writeheader()
        writer.writerows(result["steps"])

    steps = result["steps"]
    unit_label = "Пользователи" if result["configuration"].get("metric") == "users" else "Устройства"
    lines = ["# Воронка AppMetrica", "", f"| Шаг | {unit_label} | Конверсия к предыдущему | Конверсия от первого | Потеря |", "|---|---:|---:|---:|---:|"]
    for row in steps:
        count_text = (
            str(row["count"])
            if row["count"] == row["count_upper"]
            else f"{row['count']}–{row['count_upper']}"
        )
        relative_text = percent(row["relative_conversion"])
        relative_upper_text = percent(row["relative_conversion_upper"])
        if relative_text != relative_upper_text:
            relative_text += f"–{relative_upper_text}"
        absolute_text = percent(row["absolute_conversion"])
        absolute_upper_text = percent(row["absolute_conversion_upper"])
        if absolute_text != absolute_upper_text:
            absolute_text += f"–{absolute_upper_text}"
        drop_text = str(row["drop_count"])
        if row["drop_count"] != row["drop_count_upper"]:
            drop_text += f"–{row['drop_count_upper']}"
        drop_rate_text = percent(row["drop_rate"])
        drop_rate_upper_text = percent(row["drop_rate_upper"])
        if drop_rate_text != drop_rate_upper_text:
            drop_rate_text += f"–{drop_rate_upper_text}"
        lines.append(
            f"| {row['step']}. {row['name']} | {count_text} | "
            f"{relative_text} | {absolute_text} | "
            f"{drop_text} ({drop_rate_text}) |"
        )
    by_count = result.get("largest_drop_by_count_step")
    by_rate = result.get("largest_drop_by_rate_step")
    if by_count:
        row = steps[by_count - 1]
        drop_summary = str(row["drop_count"])
        if row["drop_count"] != row["drop_count_upper"]:
            drop_summary += f"–{row['drop_count_upper']}"
        lines.extend(["", f"Самая большая абсолютная просадка — перед шагом {by_count} «{row['name']}»: {drop_summary}."])
    if by_rate:
        row = steps[by_rate - 1]
        lines.append(f"Самая большая относительная просадка — перед шагом {by_rate} «{row['name']}»: {percent(row['drop_rate'])}.")
    if result.get("warnings", {}).get("same_second_groups"):
        lines.extend(
            [
                "",
                "Диапазон в числе пользователей означает, что события разных шагов попали в одну секунду; Logs API не позволяет восстановить их порядок точнее.",
            ]
        )
    (output_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    width = 900
    row_height = 74
    height = 50 + row_height * len(steps)
    max_count = steps[0]["count"] if steps else 0
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.label{font-size:15px}.value{font-size:14px;font-weight:700}</style>',
    ]
    for index, row in enumerate(steps):
        y = 24 + index * row_height
        bar_width = 0 if not max_count else int(350 * row["count"] / max_count)
        count_text = (
            str(row["count"])
            if row["count"] == row["count_upper"]
            else f"{row['count']}–{row['count_upper']}"
        )
        svg.append(f'<text class="label" x="20" y="{y + 20}">{html.escape(str(row["step"]) + ". " + row["name"])}</text>')
        svg.append(f'<rect x="240" y="{y}" width="{bar_width}" height="32" rx="6" fill="#ffcc00"/>')
        svg.append(f'<text class="value" x="{min(600, 250 + bar_width)}" y="{y + 21}">{count_text} · {percent(row["absolute_conversion"])}</text>')
    svg.append("</svg>")
    (output_dir / "funnel.svg").write_text("\n".join(svg), encoding="utf-8")


def main() -> int:
    args = parse_args()
    token = os.environ.get("APPMETRICA_OAUTH_TOKEN", "")
    try:
        config = load_json(args.config)
        validate_config(config)
        if args.events_json:
            events = parse_events(load_json(args.events_json))
            session_meta: dict[str, int] = {}
        else:
            if not token:
                raise FunnelError("APPMETRICA_OAUTH_TOKEN is not set")
            events = fetch_required_logs(
                config, token, args.poll_seconds, args.max_wait_seconds, args.timeout
            )
            session_meta = {}
            if config["metric"] == "users":
                events, session_meta = classify_from_session_starts(config, events)

        required_sources = conditions_by_source(config)
        if config["session_scope"] == "one" and "session_start" in required_sources:
            raise FunnelError(
                "Exact one-session funnels with session_start are unavailable: "
                "the session starts endpoint does not return installation_id"
            )
        if config["segment_filter"] and set(required_sources) != {"event"}:
            raise FunnelError(
                "Segments for mixed-source funnels are not yet supported exactly"
            )
        needs_classification = (
            config["metric"] == "users"
            or config["session_scope"] == "one"
            or bool(config.get("segment_filter"))
        )
        api_meta = {"sampled": False, "sample_share": 1.0, "rows": 0, "requests": 0}
        classification_meta = {
            "classification_ambiguities": 0,
            "classification_missing": 0,
            "classification_count_mismatch": 0,
            "classification_collapsed_rows": 0,
            "segment_partial_keys": 0,
            "segment_extra_rows": 0,
            **session_meta,
        }
        events_for_completeness = events
        if needs_classification:
            already_classified = [event for event in events if event.session_type is not None]
            unclassified = [event for event in events if event.session_type is None]
            if unclassified:
                if args.classification_json:
                    classification = load_json(args.classification_json)
                    if isinstance(classification, dict) and classification.get("sampled"):
                        raise SampledDataError(
                            "Offline classification is sampled; exact calculation stopped"
                        )
                else:
                    if not token:
                        raise FunnelError("APPMETRICA_OAUTH_TOKEN is not set")
                    classification = []
                    for source, names in required_sources.items():
                        if source not in SOURCE_REPORTING:
                            continue
                        source_rows, source_meta = fetch_source_classification(
                            config, token, source, names, args.page_size, args.timeout
                        )
                        classification.extend(source_rows)
                        api_meta["rows"] += source_meta["rows"]
                        api_meta["requests"] += source_meta["requests"]
                        api_meta["sample_share"] = min(
                            api_meta["sample_share"], source_meta["sample_share"]
                        )
                classified, exact_meta = apply_classification(
                    unclassified, classification
                )
                events = already_classified + classified
                classification_meta.update(exact_meta)
            events_for_completeness = events
            if config["segment_filter"]:
                if args.segment_classification_json:
                    segment_classification = load_json(args.segment_classification_json)
                    if (
                        isinstance(segment_classification, dict)
                        and segment_classification.get("sampled")
                    ):
                        raise SampledDataError(
                            "Offline segment classification is sampled; exact calculation stopped"
                        )
                else:
                    if not token:
                        raise FunnelError("APPMETRICA_OAUTH_TOKEN is not set")
                    segment_classification, segment_meta = fetch_classification(
                        config,
                        token,
                        args.page_size,
                        args.timeout,
                        filters=config["segment_filter"],
                    )
                    api_meta["rows"] += segment_meta["rows"]
                    api_meta["requests"] += 1
                    api_meta["sample_share"] = min(
                        api_meta["sample_share"], segment_meta["sample_share"]
                    )
                events, segment_quality = apply_segment_mask(
                    events, segment_classification
                )
                classification_meta.update(segment_quality)

        if not args.events_json:
            completeness_checks = validate_event_completeness(
                config, events_for_completeness, token, args.timeout
            )
            classification_meta["completeness_checks"] = completeness_checks
            api_meta["requests"] += len(completeness_checks)

        result = calculate(config, events)
        result["data_quality"] = {**api_meta, **classification_meta}
        write_outputs(Path(args.output_dir), result)
        print(
            json.dumps(
                {
                    "output_dir": str(Path(args.output_dir).resolve()),
                    "events_used": len(events),
                    "steps": len(result["steps"]),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except FunnelError as error:
        print(mask(str(error), token), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
