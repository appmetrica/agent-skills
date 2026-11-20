import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("funnel.py")
SPEC = importlib.util.spec_from_file_location("funnel", MODULE_PATH)
funnel = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = funnel
SPEC.loader.exec_module(funnel)


def event(
    device,
    timestamp,
    name,
    session="1",
    install="i",
    params=None,
    ordinal=0,
    source="event",
):
    return funnel.Event(
        device_id=str(device),
        installation_id=install,
        session_id=str(session),
        timestamp=timestamp,
        name=name,
        params=params or {},
        ordinal=ordinal,
        source=source,
    )


def config(**overrides):
    value = {
        "app_id": 1,
        "date_from": "2026-09-01",
        "date_to": "2026-09-01",
        "timezone": "UTC",
        "metric": "devices",
        "session_scope": "any",
        "allow_intermediate_events": True,
        "window_seconds": 100,
        "segment_filter": "",
        "steps": [
            {"name": "A", "any_of": [{"event": "a"}]},
            {"name": "B", "any_of": [{"event": "b"}]},
            {"name": "C", "any_of": [{"event": "c"}]},
        ],
    }
    value.update(overrides)
    return value


class FunnelTests(unittest.TestCase):
    def test_event_json_is_requested_only_for_parameter_filters(self):
        without_params = config(
            steps=[
                {"name": "Login", "any_of": [{"event": "login"}]},
                {"name": "Buy", "any_of": [{"event": "buy"}]},
            ]
        )
        with_params = config(
            steps=[
                {
                    "name": "Login",
                    "any_of": [
                        {
                            "event": "login",
                            "params": [
                                {"path": "method", "op": "eq", "value": "sso"}
                            ],
                        }
                    ],
                },
                {"name": "Buy", "any_of": [{"event": "buy"}]},
            ]
        )
        self.assertNotIn("event_json", funnel.event_fields_for_name(without_params, "login"))
        self.assertIn("event_json", funnel.event_fields_for_name(with_params, "login"))

    def test_logs_are_split_into_local_calendar_days(self):
        value = config(
            date_from="2026-09-17",
            date_to="2026-09-19",
            timezone="Europe/Moscow",
        )
        chunks = funnel.log_day_chunks(value)
        self.assertEqual(3, len(chunks))
        self.assertEqual("2026-09-17 00:00:00", chunks[0]["date_from"])
        self.assertEqual("2026-09-17 23:59:59", chunks[0]["date_to"])
        self.assertEqual("2026-09-19 23:59:59", chunks[-1]["date_to"])

    def test_completeness_guard_rejects_material_truncation(self):
        with self.assertRaises(funnel.FunnelError):
            funnel.validate_completeness_ratio("event", "login", 145680, 151433)
        ratio = funnel.validate_completeness_ratio("event", "login", 151400, 151433)
        self.assertGreater(ratio, funnel.MIN_COMPLETENESS_RATIO)

    def test_session_starts_classify_foreground_and_cover_prior_day(self):
        value = config(
            metric="users",
            window_seconds=None,
            steps=[
                {"name": "Start", "any_of": [{"source": "session_start", "event": "start"}]},
                {"name": "Login", "any_of": [{"event": "login"}]},
            ],
        )
        report_start = int(
            funnel.datetime(2026, 9, 1, tzinfo=funnel.timezone.utc).timestamp()
        )
        rows = [
            funnel.Event(
                "d1", "", "s1", report_start - 60, "start", {}, 0,
                "foreground", "session_start"
            ),
            event("d1", report_start + 10, "login", session="s1", ordinal=1),
            event("d2", report_start + 20, "login", session="background", ordinal=2),
        ]
        classified, meta = funnel.classify_from_session_starts(value, rows)
        self.assertEqual(
            ["foreground", "background"],
            [row.session_type for row in classified],
        )
        self.assertEqual(1, meta["session_classified_foreground"])
        self.assertEqual(1, meta["session_classified_background"])

    def test_same_second_cross_step_events_produce_bounds(self):
        value = config(steps=config()["steps"][:2], window_seconds=None)
        result = funnel.calculate(
            value,
            [
                event("d", 1, "a", ordinal=0),
                event("d", 1, "b", ordinal=1),
            ],
        )
        self.assertEqual(0, result["steps"][1]["count"])
        self.assertEqual(1, result["steps"][1]["count_upper"])
        self.assertEqual(1, result["warnings"]["same_second_groups"])

    def test_config_requires_valid_iana_timezone(self):
        value = config(timezone="Mars/Olympus")
        with self.assertRaises(funnel.FunnelError):
            funnel.validate_config(value)

    def test_config_allows_no_additional_window(self):
        value = config(window_seconds=None)
        funnel.validate_config(value)
        result = funnel.calculate(
            value,
            [event("d", 1, "a", ordinal=0), event("d", 10**9, "b", ordinal=1)],
        )
        self.assertEqual([1, 1, 0], [row["count"] for row in result["steps"]])

    def test_devices_count_all_events(self):
        events = [
            event("d1", 1, "a", ordinal=0),
            event("d1", 2, "b", ordinal=1),
            event("d1", 3, "c", ordinal=2),
            event("d2", 1, "a", ordinal=3),
            event("d2", 2, "b", ordinal=4),
        ]
        result = funnel.calculate(config(), events)
        self.assertEqual([2, 2, 1], [row["count"] for row in result["steps"]])
        self.assertEqual(3, result["largest_drop_by_count_step"])

    def test_users_exclude_background(self):
        raw = [event("d1", 1, "a", ordinal=0), event("d1", 2, "b", ordinal=1)]
        classified = [
            funnel.replace(raw[0], session_type="foreground"),
            funnel.replace(raw[1], session_type="background"),
        ]
        result = funnel.calculate(
            config(metric="users", steps=config()["steps"][:2]), classified
        )
        self.assertEqual([1, 0], [row["count"] for row in result["steps"]])

    def test_one_session_does_not_cross_session_boundary(self):
        events = [event("d", 1, "a", session="1"), event("d", 2, "b", session="2")]
        any_result = funnel.calculate(
            config(steps=config()["steps"][:2], session_scope="any"), events
        )
        one_result = funnel.calculate(
            config(steps=config()["steps"][:2], session_scope="one"), events
        )
        self.assertEqual([1, 1], [row["count"] for row in any_result["steps"]])
        self.assertEqual([1, 0], [row["count"] for row in one_result["steps"]])

    def test_global_window_can_restart_from_later_first_step(self):
        events = [
            event("d", 1, "a", ordinal=0),
            event("d", 90, "a", ordinal=1),
            event("d", 95, "b", ordinal=2),
        ]
        result = funnel.calculate(
            config(steps=config()["steps"][:2], window_seconds=10), events
        )
        self.assertEqual([1, 1], [row["count"] for row in result["steps"]])

    def test_intermediate_event_setting(self):
        events = [
            event("d", 1, "a", ordinal=0),
            event("d", 2, "x", ordinal=1),
            event("d", 3, "b", ordinal=2),
        ]
        allowed = funnel.calculate(
            config(steps=config()["steps"][:2], allow_intermediate_events=True), events
        )
        strict = funnel.calculate(
            config(steps=config()["steps"][:2], allow_intermediate_events=False), events
        )
        self.assertEqual(1, allowed["steps"][1]["count"])
        self.assertEqual(0, strict["steps"][1]["count"])

    def test_or_and_nested_parameter_filter(self):
        steps = [
            {
                "name": "Catalog",
                "any_of": [
                    {"event": "catalog"},
                    {
                        "event": "screen",
                        "params": [{"path": "screen.name", "op": "eq", "value": "catalog"}],
                    },
                ],
            },
            {"name": "Buy", "any_of": [{"event": "buy"}]},
        ]
        events = [
            event("d", 1, "screen", params={"screen": {"name": "catalog"}}, ordinal=0),
            event("d", 2, "buy", ordinal=1),
        ]
        result = funnel.calculate(config(steps=steps), events)
        self.assertEqual([1, 1], [row["count"] for row in result["steps"]])

    def test_mixed_sources_do_not_collide_by_name(self):
        steps = [
            {"name": "Start", "any_of": [{"source": "session_start", "event": "start"}]},
            {"name": "Login", "any_of": [{"event": "login"}]},
            {"name": "Purchase", "any_of": [{"source": "ecommerce", "event": "purchase"}]},
        ]
        events = [
            event("d", 1, "start", ordinal=0, source="session_start"),
            event("d", 2, "login", ordinal=1),
            event("d", 3, "purchase", ordinal=2, source="ecommerce"),
        ]
        result = funnel.calculate(config(steps=steps, window_seconds=None), events)
        self.assertEqual([1, 1, 1], [row["count"] for row in result["steps"]])

    def test_parse_session_start_and_ecommerce(self):
        starts = funnel.parse_session_starts(
            [{"appmetrica_device_id": 7, "session_id": 8, "session_start_timestamp": 9}]
        )
        purchases = funnel.parse_ecommerce(
            [
                {
                    "appmetrica_device_id": 7,
                    "installation_id": "i",
                    "session_id": 8,
                    "event_timestamp": 10,
                    "ecom_type": "purchase",
                }
            ],
            ordinal_start=1,
        )
        self.assertEqual(("session_start", "start", "foreground"), (starts[0].source, starts[0].name, starts[0].session_type))
        self.assertEqual(("ecommerce", "purchase", None), (purchases[0].source, purchases[0].name, purchases[0].session_type))

    def test_reporting_filter_uses_source_family(self):
        start = funnel.datetime(2026, 9, 17, tzinfo=funnel.timezone.utc)
        end = start + funnel.timedelta(hours=1)
        value = funnel.reporting_filter("ym:ec2:ecomType", "purchase", start, end)
        self.assertIn("ym:ec2:dateTime", value)
        self.assertIn("ym:ec2:ecomType=='purchase'", value)

    def test_classification_exact_and_ambiguous(self):
        raw = [event("d", 0, "a")]
        second = raw[0].utc_second
        foreground = [
            {
                "appmetrica_device_id": "d",
                "session_id": "1",
                "event_name": "a",
                "event_datetime": second,
                "session_type": "foreground",
                "count": 1,
            }
        ]
        classified, meta = funnel.apply_classification(raw, foreground)
        self.assertEqual("foreground", classified[0].session_type)
        self.assertEqual(0, meta["classification_ambiguities"])
        ambiguous = foreground + [{**foreground[0], "session_type": "background"}]
        with self.assertRaises(funnel.ClassificationError):
            funnel.apply_classification(raw, ambiguous)

    def test_classification_rejects_missing_and_extra_rows(self):
        raw = [event("d", 0, "a")]
        with self.assertRaises(funnel.ClassificationError):
            funnel.apply_classification(raw, [])
        extra = [
            {
                "appmetrica_device_id": "other",
                "session_id": "1",
                "event_name": "a",
                "event_datetime": raw[0].utc_second,
                "session_type": "foreground",
                "count": 1,
            }
        ]
        with self.assertRaises(funnel.ClassificationError):
            funnel.apply_classification(raw, extra)

    def test_classification_rejects_installation_collision(self):
        raw = [event("d", 0, "a", install="i1"), event("d", 0, "a", install="i2")]
        rows = [
            {
                "appmetrica_device_id": "d",
                "session_id": "1",
                "event_name": "a",
                "event_datetime": raw[0].utc_second,
                "session_type": "foreground",
                "count": 2,
            }
        ]
        with self.assertRaises(funnel.ClassificationError):
            funnel.apply_classification(raw, rows)

    def test_segment_mask_requires_whole_classified_group(self):
        classified = [
            funnel.replace(event("d", 0, "a", ordinal=0), session_type="foreground"),
            funnel.replace(event("d", 0, "a", ordinal=1), session_type="foreground"),
        ]
        row = {
            "appmetrica_device_id": "d",
            "session_id": "1",
            "event_name": "a",
            "event_datetime": classified[0].utc_second,
            "session_type": "foreground",
            "count": 2,
        }
        selected, meta = funnel.apply_segment_mask(classified, [row])
        self.assertEqual(2, len(selected))
        self.assertEqual(0, meta["segment_partial_keys"])
        with self.assertRaises(funnel.ClassificationError):
            funnel.apply_segment_mask(classified, [{**row, "count": 1}])

    def test_same_second_cross_step_order_stops_strict_intermediate_mode(self):
        events = [event("d", 1, "a", ordinal=0), event("d", 1, "b", ordinal=1)]
        with self.assertRaises(funnel.FunnelError):
            funnel.calculate(
                config(
                    steps=config()["steps"][:2],
                    allow_intermediate_events=False,
                ),
                events,
            )

    def test_outputs_are_consistent(self):
        result = funnel.calculate(
            config(steps=config()["steps"][:2]),
            [event("d", 1, "a", ordinal=0), event("d", 2, "b", ordinal=1)],
        )
        result["data_quality"] = {
            "sampled": False,
            "classification_ambiguities": 0,
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            funnel.write_outputs(output, result)
            self.assertTrue((output / "result.json").stat().st_size)
            self.assertIn("100.00%", (output / "summary.md").read_text())
            self.assertIn("<svg", (output / "funnel.svg").read_text())
            parsed = json.loads((output / "result.json").read_text())
            self.assertEqual(1, parsed["steps"][1]["count"])

    def test_reporting_rows_are_normalized_and_sampling_stops(self):
        pages = [
            (
                200,
                {
                    "data": [
                        {
                            "dimensions": [
                                {"name": "d"},
                                {"name": "s"},
                                {"name": "foreground"},
                                {"name": "a"},
                                {"name": "2026-09-01 00:00:00"},
                            ],
                            "metrics": [2],
                        }
                    ],
                    "total_rows": 1,
                    "sampled": False,
                    "sample_share": 1,
                },
            )
        ]
        original = funnel.request_json
        try:
            funnel.request_json = lambda *_args, **_kwargs: pages.pop(0)
            rows, meta = funnel.fetch_classification(config(), "token", 100, 1)
            self.assertEqual("foreground", rows[0]["session_type"])
            self.assertEqual(2, rows[0]["count"])
            self.assertFalse(meta["sampled"])

            funnel.request_json = lambda *_args, **_kwargs: (
                200,
                {
                    "data": [],
                    "total_rows": 0,
                    "sampled": True,
                    "sample_share": 0.5,
                },
            )
            with self.assertRaises(funnel.SampledDataError):
                funnel.fetch_classification(config(), "token", 100, 1)
        finally:
            funnel.request_json = original

    def test_empty_funnel_has_no_fake_largest_drop(self):
        result = funnel.calculate(config(), [])
        self.assertEqual([0, 0, 0], [row["count"] for row in result["steps"]])
        self.assertIsNone(result["largest_drop_by_count_step"])
        self.assertIsNone(result["largest_drop_by_rate_step"])


if __name__ == "__main__":
    unittest.main()
