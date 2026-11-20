#!/usr/bin/env python3
"""Download an aggregate report from AppMetrica Reporting API."""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_ROOT = "https://api.appmetrica.yandex.com"
PATHS = {
    "table": "/stat/v1/data",
    "bytime": "/stat/v1/data/bytime",
    "drilldown": "/stat/v1/data/drilldown",
}
PAGINATED_KINDS = {"table", "drilldown"}
API_META_FIELDS = (
    "query",
    "time_intervals",
    "totals",
    "min",
    "max",
    "annotations",
    "sample_share",
    "sample_size",
    "sample_space",
    "data_lag",
    "contains_sensitive_data",
    "total_rows_rounded",
)


def parse_pair(value: str) -> tuple[str, str]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("expected KEY=VALUE")
    key, item = value.split("=", 1)
    if not key or key.lower() in {"oauth_token", "token", "authorization"}:
        raise argparse.ArgumentTypeError("invalid or sensitive parameter name")
    return key, item


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-id", required=True)
    parser.add_argument("--metrics", required=True, help="Comma-separated metric names")
    parser.add_argument("--dimensions", default="", help="Comma-separated dimension names")
    parser.add_argument("--date-from", dest="date1")
    parser.add_argument("--date-to", dest="date2")
    parser.add_argument("--filters")
    parser.add_argument("--kind", choices=PATHS, default="table")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--param", action="append", default=[], type=parse_pair)
    parser.add_argument("--max-retries", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--base-url", default=API_ROOT, help=argparse.SUPPRESS)
    return parser


def mask(text: str, token: str) -> str:
    return text.replace(token, "***") if token else text


def request_json(
    url: str, token: str, timeout: float, max_retries: int
) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"OAuth {token}", "Accept": "application/json"},
    )
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            retryable = error.code == 429 or 500 <= error.code < 600
            if retryable and attempt < max_retries:
                retry_after = error.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 2**attempt + random.random()
                time.sleep(min(delay, 30))
                continue
            body = error.read(500).decode("utf-8", errors="replace")
            raise RuntimeError(f"AppMetrica HTTP {error.code}: {mask(body, token)}") from None
        except urllib.error.URLError as error:
            if attempt < max_retries:
                time.sleep(min(2**attempt + random.random(), 30))
                continue
            raise RuntimeError(f"AppMetrica network error: {error.reason}") from None
    raise AssertionError("unreachable")


def response_meta(payload: dict[str, Any]) -> dict[str, Any]:
    return {name: payload[name] for name in API_META_FIELDS if name in payload}


def fetch(
    args: argparse.Namespace, token: str
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    params = dict(args.param)
    params.update({"id": args.app_id, "metrics": args.metrics})
    if args.dimensions:
        params["dimensions"] = args.dimensions
    if args.date1:
        params["date1"] = args.date1
    if args.date2:
        params["date2"] = args.date2
    if args.filters:
        params["filters"] = args.filters

    if args.kind not in PAGINATED_KINDS:
        url = args.base_url.rstrip("/") + PATHS[args.kind] + "?" + urllib.parse.urlencode(params)
        payload = request_json(url, token, args.timeout, args.max_retries)
        rows = payload.get("data", [])
        if not isinstance(rows, list):
            raise RuntimeError("Unexpected AppMetrica response: data is not a list")
        meta = {
            "rows": len(rows),
            "requests": 1,
            "sampled": bool(payload.get("sampled", False)),
            "total_rows": payload.get("total_rows", len(rows)),
            "sample_share": payload.get("sample_share"),
            "data_lag": payload.get("data_lag"),
        }
        return rows, meta, response_meta(payload)

    offset = int(params.pop("offset", 1))
    limit = args.limit
    rows: list[dict[str, Any]] = []
    responses = 0
    sampled = False
    last_payload: dict[str, Any] = {}
    first_payload: dict[str, Any] = {}
    while True:
        page_params = {**params, "limit": limit, "offset": offset}
        url = args.base_url.rstrip("/") + PATHS[args.kind] + "?" + urllib.parse.urlencode(page_params)
        payload = request_json(url, token, args.timeout, args.max_retries)
        if not first_payload:
            first_payload = payload
        last_payload = payload
        page = payload.get("data", [])
        if not isinstance(page, list):
            raise RuntimeError("Unexpected AppMetrica response: data is not a list")
        rows.extend(page)
        responses += 1
        sampled = sampled or bool(payload.get("sampled", False))
        total = int(payload.get("total_rows", len(rows)))
        if not page or len(rows) >= total or len(page) < limit:
            break
        offset += len(page)

    meta = {
        "rows": len(rows),
        "requests": responses,
        "sampled": sampled,
        "total_rows": last_payload.get("total_rows", len(rows)),
        "sample_share": last_payload.get("sample_share"),
        "data_lag": last_payload.get("data_lag"),
    }
    api_meta = response_meta(first_payload)
    api_meta.update(response_meta(last_payload))
    return rows, meta, api_meta


def dimension_value(value: Any) -> Any:
    if isinstance(value, dict):
        return value.get("name", value.get("id", json.dumps(value, ensure_ascii=False)))
    return value


def write_table_csv(
    path: Path, rows: list[dict[str, Any]], dimensions: list[str], metrics: list[str]
) -> None:
    columns = dimensions + metrics
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            dim_values = row.get("dimensions", [])
            metric_values = row.get("metrics", [])
            writer.writerow(
                {**{name: dimension_value(value) for name, value in zip(dimensions, dim_values)},
                 **{name: value for name, value in zip(metrics, metric_values)}}
            )


def write_drilldown_csv(
    path: Path,
    rows: list[dict[str, Any]],
    dimensions: list[str],
    metrics: list[str],
    parent_id: str,
) -> None:
    depth = len([item for item in parent_id.split(",") if item])
    dimension_name = dimensions[min(depth, len(dimensions) - 1)] if dimensions else "dimension"
    columns = [dimension_name, *metrics, "expand"]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            metric_values = row.get("metrics", [])
            writer.writerow(
                {
                    dimension_name: dimension_value(row.get("dimension")),
                    **{name: value for name, value in zip(metrics, metric_values)},
                    "expand": row.get("expand"),
                }
            )


def interval_bounds(value: Any) -> tuple[Any, Any]:
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return value[0], value[1]
    if isinstance(value, dict):
        return value.get("date1", value.get("start")), value.get("date2", value.get("end"))
    return value, value


def write_bytime_csv(
    path: Path,
    rows: list[dict[str, Any]],
    dimensions: list[str],
    metrics: list[str],
    time_intervals: Any,
) -> None:
    if not isinstance(time_intervals, list) or not time_intervals:
        raise RuntimeError("Bytime CSV requires time_intervals in the API response; use JSON output")
    columns = [*dimensions, "period_start", "period_end", *metrics]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            dim_values = row.get("dimensions", [])
            metric_series = row.get("metrics", [])
            if len(metric_series) != len(metrics) or any(not isinstance(series, list) for series in metric_series):
                raise RuntimeError("Unexpected bytime response: metrics are not time series")
            for index, interval in enumerate(time_intervals):
                period_start, period_end = interval_bounds(interval)
                writer.writerow(
                    {
                        **{name: dimension_value(value) for name, value in zip(dimensions, dim_values)},
                        "period_start": period_start,
                        "period_end": period_end,
                        **{
                            name: series[index] if index < len(series) else None
                            for name, series in zip(metrics, metric_series)
                        },
                    }
                )


def write_csv(
    path: Path,
    rows: list[dict[str, Any]],
    dimensions: list[str],
    metrics: list[str],
    kind: str,
    params: dict[str, str],
    api_meta: dict[str, Any],
) -> None:
    if kind == "table":
        write_table_csv(path, rows, dimensions, metrics)
    elif kind == "drilldown":
        write_drilldown_csv(path, rows, dimensions, metrics, params.get("parent_id", ""))
    else:
        write_bytime_csv(path, rows, dimensions, metrics, api_meta.get("time_intervals"))


def main() -> int:
    args = build_parser().parse_args()
    token = os.environ.get("APPMETRICA_OAUTH_TOKEN", "")
    if not token:
        print("APPMETRICA_OAUTH_TOKEN is not set", file=sys.stderr)
        return 2
    if args.limit <= 0:
        print("--limit must be positive", file=sys.stderr)
        return 2
    if args.base_url != API_ROOT and os.environ.get("APPMETRICA_ALLOW_TEST_URL") != "1":
        print("Custom --base-url is allowed only for local tests", file=sys.stderr)
        return 2

    try:
        rows, meta, api_meta = fetch(args, token)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.format == "json":
            args.output.write_text(
                json.dumps({"data": rows, "meta": meta, "api_meta": api_meta}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        else:
            dimensions = [item for item in args.dimensions.split(",") if item]
            metrics = [item for item in args.metrics.split(",") if item]
            write_csv(args.output, rows, dimensions, metrics, args.kind, dict(args.param), api_meta)
    except (OSError, ValueError, RuntimeError) as error:
        print(mask(str(error), token), file=sys.stderr)
        return 1

    print(json.dumps({"output": str(args.output.resolve()), **meta}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
