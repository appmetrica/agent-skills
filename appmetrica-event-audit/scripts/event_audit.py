#!/usr/bin/env python3
"""Audit AppMetrica events against an industry-specific recommended set."""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


API_ROOT = "https://api.appmetrica.yandex.com/stat/v1/data"
REPORT_SPECS = {
    "installation": {
        "metrics": ["ym:i:installEvents"],
        "dimensions": ["ym:i:operatingSystem"],
    },
    "event": {
        "metrics": ["ym:ce2:allEvents"],
        "dimensions": ["ym:ce2:eventLabel", "ym:ce2:operatingSystem"],
    },
    "revenue": {
        "metrics": [
            "ym:r2:purchases",
            "ym:r2:inappInvalidRevenueDevices",
            "ym:r2:inappRevenue<currency>",
        ],
        "dimensions": [
            "ym:r2:inappRevenueType",
            "ym:r2:operatingSystem",
            "ym:r2:revenueCurrency",
        ],
        "params": {"currency": "RUB"},
    },
    "ad_revenue": {
        "metrics": ["ym:r2:adRevenueEvents", "ym:r2:adRevenue<currency>"],
        "dimensions": ["ym:r2:operatingSystem"],
        "params": {"currency": "RUB"},
    },
    "ecommerce": {
        "metrics": [
            "ym:ec2:ecomEventsProductView",
            "ym:ec2:ecomEventsAddToCart",
            "ym:ec2:ecomEventsBeginCheckout",
            "ym:ec2:ecomOrdersCount",
            "ym:ec2:ecomRevenueFiat<currency>",
        ],
        "dimensions": ["ym:ec2:operatingSystem"],
        "params": {"currency": "RUB"},
    },
}
SUPPORTED_PLATFORMS = {"android", "ios"}
FIXTURE_NAMES = {
    "installation": "installations.json",
    "event": "events.json",
    "revenue": "revenue_events.json",
    "ad_revenue": "ad_revenue_events.json",
    "ecommerce": "ecommerce_events.json",
}
EVENT_PURPOSES_RU = {
    "installation": "Показывает приток новой аудитории и служит базой для анализа привлечения и конверсии новых пользователей.",
    "achieved_level": "Показывает прогресс игроков и помогает находить уровни, на которых падают вовлечение и удержание.",
    "completed_tutorial": "Показывает завершение онбординга и помогает измерять переход к самостоятельному использованию продукта.",
    "unlocked_achievement": "Отражает значимые достижения и помогает оценивать глубину вовлечения игроков.",
    "spent_time_in_app": "Помогает измерять глубину использования продукта и сравнивать вовлечение разных сегментов.",
    "one_time_purchase": "Даёт типизированные данные о покупках, сумме и валюте для анализа монетизации и выручки.",
    "ad_revenue": "Позволяет измерять рекламную выручку и сравнивать её по платформам и сегментам аудитории.",
    "completed_registration": "Позволяет измерять завершение регистрации и потери между привлечением пользователя и созданием аккаунта.",
    "searched": "Показывает сформированный спрос пользователя и помогает оценивать качество поиска и навигации.",
    "show_product_card": "Показывает интерес к конкретному товару и формирует верхнюю часть товарной воронки.",
    "add_cart_item": "Фиксирует намерение купить и позволяет измерять переход от просмотра товара к корзине.",
    "begin_checkout": "Показывает начало оформления заказа и помогает находить потери перед оплатой.",
    "purchase": "Фиксирует завершённую покупку и нужен для расчёта товарной конверсии и выручки.",
    "viewed_content": "Показывает фактическое потребление контента и помогает измерять продуктовую вовлечённость.",
    "shared": "Показывает органическое распространение контента и потенциал пользовательских рекомендаций.",
}


class AuditError(RuntimeError):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Path to audit config JSON")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--fixtures-dir",
        help="Read source JSON files from this directory instead of AppMetrica API",
    )
    parser.add_argument("--timeout", type=float, default=300.0)
    return parser.parse_args()


def load_json(path: str | Path) -> Any:
    try:
        with Path(path).open(encoding="utf-8") as source:
            return json.load(source)
    except (OSError, json.JSONDecodeError) as error:
        raise AuditError(f"Cannot read JSON {path}: {error}") from None


def standards_path() -> Path:
    return Path(__file__).resolve().parents[1] / "references" / "industry-standards.json"


def parse_day(value: Any, field: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise AuditError(f"{field} must use YYYY-MM-DD format") from None


def validate_config(config: dict[str, Any], catalog: dict[str, Any]) -> None:
    required = {"app_id", "industry", "date_from", "date_to", "platforms"}
    missing = sorted(required - set(config))
    if missing:
        raise AuditError(f"Missing config fields: {', '.join(missing)}")
    if not isinstance(config["app_id"], int) or config["app_id"] <= 0:
        raise AuditError("app_id must be a positive integer")
    industries = catalog.get("industries", {})
    if config["industry"] not in industries:
        raise AuditError(
            "industry must be one of: " + ", ".join(sorted(industries))
        )
    start = parse_day(config["date_from"], "date_from")
    end = parse_day(config["date_to"], "date_to")
    if start > end:
        raise AuditError("date_from must be on or before date_to")
    platforms = config["platforms"]
    if not isinstance(platforms, list) or not platforms:
        raise AuditError("platforms must be a non-empty list")
    normalized = [str(item).lower() for item in platforms]
    if len(set(normalized)) != len(normalized) or not set(normalized) <= SUPPORTED_PLATFORMS:
        raise AuditError("platforms may contain android and/or ios without duplicates")
    mappings = config.get("custom_event_mappings", {})
    if not isinstance(mappings, dict):
        raise AuditError("custom_event_mappings must be an object")
    allowed_custom = {
        requirement["event"]
        for requirement in industries[config["industry"]]["requirements"]
        if requirement["source"] == "event"
    }
    unknown = sorted(set(mappings) - allowed_custom)
    if unknown:
        raise AuditError("Unknown custom mapping keys: " + ", ".join(unknown))
    for key, values in mappings.items():
        if not isinstance(values, list) or not values or not all(
            isinstance(item, str) and item.strip() for item in values
        ):
            raise AuditError(f"custom_event_mappings.{key} must be a non-empty string list")


def mask(text: str, token: str) -> str:
    masked = text.replace(token, "***") if token else text
    return re.sub(r"(?:y[01]_|t[01]_|AQAD-)[A-Za-z0-9._~+/=-]+", "***", masked)


def request_json(url: str, token: str, timeout: float, max_retries: int = 4) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"OAuth {token}", "Accept": "application/json"},
    )
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
                if not isinstance(payload, dict):
                    raise AuditError("Unexpected Reporting API response")
                return payload
        except urllib.error.HTTPError as error:
            retryable = error.code == 429 or 500 <= error.code < 600
            if retryable and attempt < max_retries:
                retry_after = error.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 2**attempt + random.random()
                time.sleep(min(delay, 30))
                continue
            body = error.read().decode("utf-8", errors="replace")[:500]
            raise AuditError(f"AppMetrica HTTP {error.code}: {mask(body, token)}") from None
        except urllib.error.URLError as error:
            if attempt < max_retries:
                time.sleep(min(2**attempt + random.random(), 30))
                continue
            raise AuditError(f"AppMetrica network error: {mask(str(error.reason), token)}") from None
        except TimeoutError as error:
            raise AuditError(f"AppMetrica response error: {error}") from None
    raise AssertionError("unreachable")


def payload_rows(payload: Any, label: str) -> list[dict[str, Any]]:
    rows = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise AuditError(f"{label} must be a JSON list or an object with data[]")
    return rows


def dimension_value(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("name", value.get("id", "")))
    return str(value or "")


def metric_value(values: list[Any], index: int) -> float:
    value = values[index] if index < len(values) else 0
    return number(value) or 0.0


def fetch_reporting_source(
    source: str, config: dict[str, Any], token: str, args: argparse.Namespace
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    spec = REPORT_SPECS[source]
    offset = 1
    limit = 10000
    rows: list[dict[str, Any]] = []
    sampled = False
    sample_share: float | None = None
    data_lag: int | None = None
    requests = 0
    while True:
        params = {
            "id": config["app_id"],
            "date1": config["date_from"],
            "date2": config["date_to"],
            "metrics": ",".join(spec["metrics"]),
            "dimensions": ",".join(spec["dimensions"]),
            "lang": "en",
            "limit": limit,
            "offset": offset,
            **spec.get("params", {}),
        }
        url = API_ROOT + "?" + urllib.parse.urlencode(params)
        print(f"Reporting API: {source} offset={offset}", file=sys.stderr, flush=True)
        payload = request_json(url, token, args.timeout)
        page = payload.get("data", [])
        if not isinstance(page, list):
            raise AuditError(f"Unexpected Reporting API data for {source}")
        rows.extend(page)
        requests += 1
        sampled = sampled or bool(payload.get("sampled", False))
        sample_share = payload.get("sample_share", sample_share)
        data_lag = payload.get("data_lag", data_lag)
        total = int(payload.get("total_rows", len(rows)))
        if not page or len(rows) >= total or len(page) < limit:
            break
        offset += len(page)
    return reporting_rows_to_canonical(source, rows), {
        "rows": len(rows),
        "requests": requests,
        "sampled": sampled,
        "sample_share": sample_share,
        "data_lag": data_lag,
    }


def reporting_rows_to_canonical(source: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for row in rows:
        dimensions = [dimension_value(item) for item in row.get("dimensions", [])]
        metrics = row.get("metrics", [])
        if source == "installation":
            converted.append({"os_name": dimensions[0], "count": metric_value(metrics, 0)})
        elif source == "event":
            converted.append(
                {"event_name": dimensions[0], "os_name": dimensions[1], "count": metric_value(metrics, 0)}
            )
        elif source == "revenue":
            count = metric_value(metrics, 0)
            amount = metric_value(metrics, 2)
            converted.append(
                {
                    "revenue_inapp_type": dimensions[0],
                    "os_name": dimensions[1],
                    "revenue_currency": dimensions[2],
                    "revenue_price": amount,
                    "revenue_quantity": 1,
                    "count": count,
                    "invalid_count": metric_value(metrics, 1),
                }
            )
        elif source == "ad_revenue":
            converted.append(
                {
                    "os_name": dimensions[0],
                    "ad_revenue": metric_value(metrics, 1),
                    "ad_revenue_currency": "RUB",
                    "count": metric_value(metrics, 0),
                }
            )
        elif source == "ecommerce":
            event_metrics = [
                ("show_product_card", 0),
                ("add_cart_item", 1),
                ("begin_checkout", 2),
                ("purchase", 3),
            ]
            for event_name, index in event_metrics:
                count = metric_value(metrics, index)
                if count <= 0:
                    continue
                converted.append(
                    {
                        "ecom_type": event_name,
                        "os_name": dimensions[0],
                        "count": count,
                        "ecom_cart_item_price_fiat_value": metric_value(metrics, 4),
                        "ecom_cart_item_quantity": 1,
                        "ecom_cart_item_price_fiat_unit_type": "RUB",
                    }
                )
    return converted


def normalized_platform(row: dict[str, Any]) -> str:
    value = str(row.get("os_name", "")).strip().lower()
    return value if value in SUPPORTED_PLATFORMS else "other"


def event_aliases(requirement: dict[str, Any], config: dict[str, Any]) -> list[str]:
    canonical = requirement["event"]
    mapped = config.get("custom_event_mappings", {}).get(canonical, [])
    values = [canonical, *mapped]
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))


def local_filter(
    rows: list[dict[str, Any]], source: str, requirement: dict[str, Any], config: dict[str, Any]
) -> list[dict[str, Any]]:
    expected = requirement["event"]
    if source == "event":
        aliases = set(event_aliases(requirement, config))
        return [row for row in rows if str(row.get("event_name", "")) in aliases]
    if source == "ecommerce":
        return [row for row in rows if str(row.get("ecom_type", "")) == expected]
    if source == "revenue":
        return [row for row in rows if str(row.get("revenue_inapp_type", "")) == expected]
    return list(rows)


def load_fixture_sources(
    fixtures_dir: Path, requirements: list[dict[str, Any]]
) -> dict[str, list[dict[str, Any]]]:
    required_sources = {item["source"] for item in requirements}
    loaded: dict[str, list[dict[str, Any]]] = {}
    for source in sorted(required_sources):
        path = fixtures_dir / FIXTURE_NAMES[source]
        if not path.exists():
            raise AuditError(f"Missing fixture for required source {source}: {path}")
        loaded[source] = payload_rows(load_json(path), str(path))
    return loaded


def number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def has_currency(value: Any) -> bool:
    return bool(str(value or "").strip())


def row_weight(row: dict[str, Any]) -> float:
    if "count" not in row:
        return 1.0
    return max(0.0, number(row.get("count")) or 0.0)


def quality_ok(row: dict[str, Any], quality: str) -> bool:
    if quality == "presence":
        return True
    if quality == "revenue":
        price = number(row.get("revenue_price"))
        quantity = number(row.get("revenue_quantity"))
        quantity = 1.0 if quantity is None else quantity
        return bool(price is not None and price * quantity != 0 and has_currency(row.get("revenue_currency")))
    if quality == "ad_revenue":
        value = number(row.get("ad_revenue"))
        return bool(value is not None and value != 0 and has_currency(row.get("ad_revenue_currency")))
    if quality == "ecommerce_revenue":
        price = number(row.get("ecom_cart_item_price_fiat_value"))
        quantity = number(row.get("ecom_cart_item_quantity"))
        quantity = 1.0 if quantity is None else quantity
        return bool(
            price is not None
            and price * quantity != 0
            and has_currency(row.get("ecom_cart_item_price_fiat_unit_type"))
        )
    raise AuditError(f"Unsupported quality rule: {quality}")


def quality_failures(row: dict[str, Any], quality: str) -> list[str]:
    failures: list[str] = []
    if quality == "presence":
        return failures
    if quality == "revenue":
        price = number(row.get("revenue_price"))
        quantity = number(row.get("revenue_quantity"))
        quantity = 1.0 if quantity is None else quantity
        if price is None or price * quantity == 0:
            failures.append("zero_or_missing_amount")
        if not has_currency(row.get("revenue_currency")):
            failures.append("missing_currency")
        return failures
    if quality == "ad_revenue":
        value = number(row.get("ad_revenue"))
        if value is None or value == 0:
            failures.append("zero_or_missing_amount")
        if not has_currency(row.get("ad_revenue_currency")):
            failures.append("missing_currency")
        return failures
    if quality == "ecommerce_revenue":
        price = number(row.get("ecom_cart_item_price_fiat_value"))
        quantity = number(row.get("ecom_cart_item_quantity"))
        quantity = 1.0 if quantity is None else quantity
        if price is None or price * quantity == 0:
            failures.append("zero_or_missing_amount")
        if not has_currency(row.get("ecom_cart_item_price_fiat_unit_type")):
            failures.append("missing_currency")
        return failures
    raise AuditError(f"Unsupported quality rule: {quality}")


def assess_requirement(
    requirement: dict[str, Any], rows: list[dict[str, Any]], platforms: list[str]
) -> dict[str, Any]:
    platform_results = []
    for platform in platforms:
        matching = [row for row in rows if normalized_platform(row) == platform]
        valid = [row for row in matching if quality_ok(row, requirement["quality"])]
        total_count = sum(row_weight(row) for row in matching)
        valid_count = sum(row_weight(row) for row in valid)
        invalid_count = max(0.0, total_count - valid_count)
        quality_warnings = sum(number(row.get("invalid_count")) or 0.0 for row in matching)
        quality_reasons = sorted(
            {
                reason
                for row in matching
                if not quality_ok(row, requirement["quality"])
                for reason in quality_failures(row, requirement["quality"])
            }
        )
        status = "received" if valid_count > 0 else "quality_issue" if total_count > 0 else "missing"
        platform_results.append(
            {
                "platform": platform,
                "status": status,
                "rows": total_count,
                "valid_rows": valid_count,
                "invalid_rows": invalid_count,
                "count": total_count,
                "valid_count": valid_count,
                "invalid_count": invalid_count,
                "quality_warnings": quality_warnings,
                "quality_reasons": quality_reasons,
            }
        )
    return {
        **requirement,
        "purpose": EVENT_PURPOSES_RU.get(
            requirement["id"], "Помогает оценивать прохождение соответствующего этапа пользовательского сценария."
        ),
        "platforms": platform_results,
        "fully_covered": all(item["status"] == "received" for item in platform_results),
    }


def recommendation(item: dict[str, Any], platform: dict[str, Any]) -> str:
    if platform["status"] == "quality_issue":
        if item["quality"] == "revenue":
            return "передавать ненулевую сумму, количество и ISO-валюту"
        if item["quality"] == "ad_revenue":
            return "передавать ненулевой доход и валюту рекламы"
        if item["quality"] == "ecommerce_revenue":
            return "передавать ненулевую цену, количество и валюту покупки"
    if item["source"] == "installation":
        return "проверить подключение SDK и поступление установок"
    if item["source"] == "event":
        return f"начать передавать клиентское событие {item['event']} или указать его фактическое имя в маппинге"
    if item["source"] == "ecommerce":
        return f"разметить E-commerce-событие {item['event']}"
    if item["source"] == "revenue":
        return "настроить передачу In-App Revenue"
    if item["source"] == "ad_revenue":
        return "настроить автоматический сбор или ручную передачу Ad Revenue"
    return "настроить передачу события"


def marking_details(item: dict[str, Any], platform: dict[str, Any]) -> tuple[str, str, str]:
    """Return action, anti-substitute, and verifiable done criterion."""
    name = item["name"]
    target = platform["platform"]
    if item["source"] == "installation":
        return (
            "проверить подключение SDK, наличие реальных установок и правильность ID приложения",
            "не считать запуск или произвольное клиентское событие заменой установки",
            f"в отчёте установок появляется хотя бы одна установка {target} за проверяемый период",
        )
    if item["source"] == "event":
        return (
            f"отправлять `{item['event']}` в момент завершения соответствующего пользовательского действия либо подтвердить явный маппинг существующего события",
            "не засчитывать похожее название без подтверждённой семантики",
            f"событие или подтверждённый alias появляется на {target} и имеет статус received",
        )
    if item["source"] == "revenue":
        return (
            "после подтверждённой успешной оплаты отправлять In-App Revenue с ненулевой суммой, количеством и валютой",
            "не использовать нажатие кнопки оплаты или обычное клиентское событие как замену типизированной выручке",
            f"{name} появляется на {target}, а сумма и валюта проходят проверку качества",
        )
    if item["source"] == "ad_revenue":
        return (
            "настроить автоматический сбор или ручную передачу Ad Revenue с ненулевым доходом и валютой",
            "не заменять доход событием показа рекламы без денежного значения",
            f"Ad Revenue появляется на {target} и проходит проверку качества",
        )
    if item["source"] == "ecommerce":
        minimum = "с ценой, количеством и валютой" if item["quality"] == "ecommerce_revenue" else "в момент соответствующего шага товарной воронки"
        return (
            f"отправлять E-commerce-событие `{item['event']}` {minimum}",
            "не заменять типизированный E-commerce-шаг произвольным событием без явного маппинга",
            f"{name} появляется на {target} и имеет статус received",
        )
    return (
        recommendation(item, platform),
        "не подменять сигнал событием с неподтверждённой семантикой",
        f"{name} на {target} имеет статус received",
    )


def aggregate_result(
    config: dict[str, Any], catalog: dict[str, Any], assessed: list[dict[str, Any]],
    source_meta: dict[str, dict[str, Any]] | None = None,
    event_inventory: list[dict[str, Any]] | None = None,
    data_source: str = "reporting_api",
) -> dict[str, Any]:
    total = len(assessed)
    covered = sum(item["fully_covered"] for item in assessed)
    required = [item for item in assessed if item["requirement"] == "required"]
    required_covered = sum(item["fully_covered"] for item in required)
    platform_checks = [platform for item in assessed for platform in item["platforms"]]
    status_counts = defaultdict(int)
    for item in platform_checks:
        status_counts[item["status"]] += 1
    quality_warning_checks = sum(item.get("quality_warnings", 0) > 0 for item in platform_checks)
    return {
        "application_id": config["app_id"],
        "industry": config["industry"],
        "industry_label": catalog["industries"][config["industry"]]["label_ru"],
        "period": {"date_from": config["date_from"], "date_to": config["date_to"]},
        "platforms": config["platforms"],
        "profile_version": catalog["profile_version"],
        "data_source": data_source,
        "coverage": {
            "fully_covered_events": covered,
            "total_events": total,
            "required_covered_events": required_covered,
            "required_total_events": len(required),
            "received_platform_checks": status_counts["received"],
            "quality_issue_platform_checks": status_counts["quality_issue"],
            "missing_platform_checks": status_counts["missing"],
            "quality_warning_platform_checks": quality_warning_checks,
            "total_platform_checks": len(platform_checks),
        },
        "custom_event_mappings": config.get("custom_event_mappings", {}),
        "reporting_api": {
            "sources": source_meta or {},
            "sampled": any(item.get("sampled", False) for item in (source_meta or {}).values()),
            "minimum_sample_share": min(
                [item["sample_share"] for item in (source_meta or {}).values() if item.get("sample_share") is not None],
                default=None,
            ),
            "maximum_data_lag": max(
                [item["data_lag"] for item in (source_meta or {}).values() if item.get("data_lag") is not None],
                default=None,
            ),
        },
        "event_inventory": event_inventory or [],
        "events": assessed,
    }


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    rendered = ["| " + " | ".join(map(cell, headers)) + " |"]
    rendered.append("| " + " | ".join("---" for _ in headers) + " |")
    rendered.extend("| " + " | ".join(map(cell, row)) + " |" for row in rows)
    return "\n".join(rendered)


def write_outputs(result: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "result.json").open("w", encoding="utf-8") as target:
        json.dump(result, target, ensure_ascii=False, indent=2)
        target.write("\n")

    csv_rows = []
    for event in result["events"]:
        aliases = result["custom_event_mappings"].get(event["event"], [])
        for platform in event["platforms"]:
            csv_rows.append(
                {
                    "event": event["name"],
                    "purpose": event["purpose"],
                    "requirement": event["requirement"],
                    "source": event["source"],
                    "platform": platform["platform"],
                    "status": platform["status"],
                    "rows": platform["rows"],
                    "valid_rows": platform["valid_rows"],
                    "invalid_rows": platform["invalid_rows"],
                    "count": platform["count"],
                    "valid_count": platform["valid_count"],
                    "invalid_count": platform["invalid_count"],
                    "quality_warnings": platform.get("quality_warnings", 0),
                    "quality_reasons": ", ".join(platform.get("quality_reasons", [])),
                    "mapped_names": ", ".join(aliases),
                }
            )
    with (output_dir / "audit.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(csv_rows[0]))
        writer.writeheader()
        writer.writerows(csv_rows)

    inventory_rows = result.get("event_inventory", [])
    with (output_dir / "event-inventory.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=["event_name", "platform", "count"])
        writer.writeheader()
        writer.writerows(inventory_rows)

    coverage = result["coverage"]
    lines = [
        "# Аудит событий AppMetrica",
        "",
        f"- Приложение: `{result['application_id']}`",
        f"- Отрасль: {result['industry_label']} (`{result['industry']}`)",
        f"- Период: {result['period']['date_from']} — {result['period']['date_to']}",
        f"- Платформы: {', '.join(result['platforms'])}",
        f"- Покрыто полностью: **{coverage['fully_covered_events']} из {coverage['total_events']}** рекомендованных событий",
        f"- Обязательные: **{coverage['required_covered_events']} из {coverage['required_total_events']}**",
        f"- Источник: {'AppMetrica Reporting API' if result.get('data_source') == 'reporting_api' else 'локальные fixtures'}",
        "",
        "Событие считается полностью покрытым, только если оно найдено с нужным качеством на каждой выбранной платформе.",
        "",
        "## Что проверялось и зачем",
        "",
    ]
    status_labels = {"received": "получено", "missing": "не найдено", "quality_issue": "ошибка качества"}
    rows = []
    for event in result["events"]:
        for platform in event["platforms"]:
            rows.append(
                [
                    event["name"],
                    event["purpose"],
                    "обязательное" if event["requirement"] == "required" else "рекомендованное",
                    platform["platform"],
                    status_labels[platform["status"]],
                    platform["valid_rows"],
                    platform["invalid_rows"],
                    platform.get("quality_warnings", 0),
                    ", ".join(platform.get("quality_reasons", [])),
                ]
            )
    lines.append(markdown_table(["Событие", "Зачем нужно", "Уровень", "Платформа", "Статус", "Валидных событий", "Невалидных событий", "Предупреждений качества", "Причины качества"], rows))

    reporting = result.get("reporting_api", {})
    if reporting.get("sampled"):
        lines.extend(
            [
                "",
                f"> Данные семплированы. Минимальная доля выборки: {reporting.get('minimum_sample_share')}. Числа являются оценкой.",
            ]
        )

    warnings = [
        (event, platform)
        for event in result["events"]
        for platform in event["platforms"]
        if platform.get("quality_warnings", 0) > 0 or platform.get("invalid_count", 0) > 0
    ]
    if warnings:
        lines.extend(["", "## Предупреждения качества", ""])
        for event, platform in warnings:
            warning_source = (
                "Reporting API сообщает"
                if result.get("data_source") == "reporting_api"
                else "В локальных fixtures найдено"
            )
            lines.append(
                f"- **{event['name']} · {platform['platform']}**: {warning_source} "
                f"невалидных событий: {platform.get('invalid_count', 0):g}; "
                f"агрегированных предупреждений качества: {platform.get('quality_warnings', 0):g}; "
                f"причины: {', '.join(platform.get('quality_reasons', [])) or 'агрегированное предупреждение API'}. "
                "Сигнал засчитан только при наличии валидных данных; проблемные события нужно проверить отдельно."
            )

    lines.extend(["", "## Разбор каждого сигнала", ""])
    for event in result["events"]:
        marker = "обязательное" if event["requirement"] == "required" else "рекомендованное"
        lines.extend([f"### {event['name']} — {marker}", "", event["purpose"], ""])
        for platform in event["platforms"]:
            label = status_labels[platform["status"]]
            if platform["status"] == "received":
                detail = f"найдено валидных записей: {platform['valid_rows']}"
            elif platform["status"] == "quality_issue":
                detail = f"найдено записей: {platform['rows']}, но все требуют исправления качества"
            else:
                detail = "записей за выбранный период нет"
            lines.append(f"- **{platform['platform']} — {label}:** {detail}.")
        if event["fully_covered"]:
            lines.append("- **Что это означает:** сигнал доступен на всех выбранных платформах и может использоваться в соответствующем анализе.")
        else:
            unavailable = ", ".join(
                item["platform"] for item in event["platforms"] if item["status"] != "received"
            )
            lines.append(
                f"- **Что это означает:** сопоставимый анализ этого этапа пока неполон; нет валидного сигнала для: {unavailable}."
            )
        lines.append("")

    gaps = []
    for event in result["events"]:
        for platform in event["platforms"]:
            if platform["status"] != "received":
                gaps.append((event["effort_rank"], event["requirement"] != "required", event, platform))
    gaps.sort(key=lambda item: (item[0], item[1], item[2]["name"], item[3]["platform"]))
    lines.extend(["", "## Что нужно разметить", ""])
    if not gaps:
        lines.append("Все события из рекомендованного набора найдены с нужным качеством на выбранных платформах.")
    else:
        for _, _, event, platform in gaps:
            marker = "обязательно" if event["requirement"] == "required" else "рекомендуется"
            priority = 1 if event["requirement"] == "required" else 2
            action, anti_substitute, done = marking_details(event, platform)
            lines.extend(
                [
                    f"### Приоритет {priority} — {event['name']} · {platform['platform']}",
                    "",
                    f"- **Статус:** {status_labels[platform['status']]} ({marker}).",
                    *(
                        [f"- **Причины качества:** {', '.join(platform.get('quality_reasons', []))}."]
                        if platform.get("quality_reasons")
                        else []
                    ),
                    f"- **Что сделать:** {action}.",
                    f"- **Не заменять:** {anti_substitute}.",
                    f"- **Критерий готовности:** {done}.",
                    "",
                ]
            )

    covered_items = [event for event in result["events"] if event["fully_covered"]]
    lines.extend(["", "## Что уже покрыто", ""])
    if covered_items:
        for event in covered_items:
            aliases = result["custom_event_mappings"].get(event["event"], [])
            mapping_note = (
                "; сохранить подтверждённый маппинг: " + ", ".join(f"`{item}`" for item in aliases)
                if aliases
                else ""
            )
            lines.append(f"- **{event['name']}** — новая разметка не нужна{mapping_note}.")
    else:
        lines.append("Полностью покрытых сигналов пока нет.")

    mappings = result["custom_event_mappings"]
    if mappings:
        lines.extend(["", "## Использованный маппинг клиентских событий", ""])
        for canonical, aliases in mappings.items():
            lines.append(f"- `{canonical}` ← {', '.join(f'`{item}`' for item in aliases)}")

    lines.extend(
        [
            "",
            "## Ограничения",
            "",
            "- Отрасль указана пользователем; она не определяется по bundle ID, категории стора или внутренним данным.",
            "- Проверяется факт поступления данных за выбранный период. Отсутствие строк не доказывает, что SDK никогда не был настроен.",
            "- Произвольные имена клиентских событий не сопоставляются по смыслу автоматически. Если имя отличается, нужен явный маппинг пользователя.",
            "- Офферные Product Flow-события, старты сессий и profile ID не входят в текущий событийный конфиг внутреннего аудита и не включены в знаменатель.",
            "- В отчёте нет сырых идентификаторов устройств; сохраняются только агрегированные количества.",
        ]
    )
    (output_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args: argparse.Namespace) -> dict[str, Any]:
    config = load_json(args.config)
    if not isinstance(config, dict):
        raise AuditError("config must be a JSON object")
    catalog = load_json(standards_path())
    validate_config(config, catalog)
    config["platforms"] = [str(item).lower() for item in config["platforms"]]
    requirements = catalog["industries"][config["industry"]]["requirements"]

    sources: dict[str, list[dict[str, Any]]]
    source_meta: dict[str, dict[str, Any]] = {}
    token = ""
    if args.fixtures_dir:
        sources = load_fixture_sources(Path(args.fixtures_dir), requirements)
    else:
        token = os.environ.get("APPMETRICA_OAUTH_TOKEN", "")
        if not token:
            raise AuditError("APPMETRICA_OAUTH_TOKEN is not set")
        sources = {}
        for source in sorted({item["source"] for item in requirements}):
            sources[source], source_meta[source] = fetch_reporting_source(
                source, config, token, args
            )

    assessed = []
    for requirement in requirements:
        source = requirement["source"]
        rows = local_filter(sources[source], source, requirement, config)
        assessed.append(assess_requirement(requirement, rows, config["platforms"]))

    event_inventory = []
    for row in sources.get("event", []):
        event_inventory.append(
            {
                "event_name": row.get("event_name", ""),
                "platform": normalized_platform(row),
                "count": row_weight(row),
            }
        )
    result = aggregate_result(
        config,
        catalog,
        assessed,
        source_meta=source_meta,
        event_inventory=event_inventory,
        data_source="fixtures" if args.fixtures_dir else "reporting_api",
    )
    write_outputs(result, Path(args.output_dir))
    return result


def main() -> int:
    args = parse_args()
    try:
        result = run(args)
    except AuditError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    coverage = result["coverage"]
    print(
        f"Covered {coverage['fully_covered_events']}/{coverage['total_events']} events; "
        f"results: {Path(args.output_dir).resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
