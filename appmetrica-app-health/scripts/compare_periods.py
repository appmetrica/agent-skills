#!/usr/bin/env python3
"""Compare totals from two JSON exports produced by appmetrica-reporting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_totals(path: Path) -> tuple[list[str], list[Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    api_meta = payload.get("api_meta") or {}
    query = api_meta.get("query") or {}
    metrics = query.get("metrics") or []
    if isinstance(metrics, str):
        metrics = [part for part in metrics.split(",") if part]

    totals = api_meta.get("totals")
    if totals is None:
        rows = payload.get("data") or []
        if len(rows) == 1:
            totals = rows[0].get("metrics")

    if not isinstance(metrics, list) or not isinstance(totals, list):
        raise ValueError(f"{path}: expected api_meta.query.metrics and api_meta.totals")
    if len(metrics) != len(totals):
        raise ValueError(f"{path}: metrics/totals length mismatch")
    return metrics, totals


def compare(current_path: Path, previous_path: Path) -> list[dict[str, Any]]:
    current_metrics, current_values = load_totals(current_path)
    previous_metrics, previous_values = load_totals(previous_path)
    if current_metrics != previous_metrics:
        raise ValueError("Current and previous exports contain different metrics or order")

    result: list[dict[str, Any]] = []
    for metric, current, previous in zip(current_metrics, current_values, previous_values):
        row: dict[str, Any] = {
            "metric": metric,
            "current": current,
            "previous": previous,
            "delta": None,
            "delta_pct": None,
            "status": "ok",
        }
        if current is None or previous is None:
            row["status"] = "no_data"
        elif not isinstance(current, (int, float)) or not isinstance(previous, (int, float)):
            row["status"] = "non_numeric"
        else:
            row["delta"] = current - previous
            if previous == 0:
                row["status"] = "new" if current > 0 else "unchanged_zero"
            else:
                row["delta_pct"] = (current - previous) / abs(previous) * 100
        result.append(row)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--current", required=True, type=Path)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    rendered = json.dumps(
        {"comparisons": compare(args.current, args.previous)},
        ensure_ascii=False,
        indent=2,
    )
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
