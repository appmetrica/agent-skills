#!/usr/bin/env python3

import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPT = Path(__file__).with_name("report.py")


class Handler(BaseHTTPRequestHandler):
    calls = 0
    requests = []

    def do_GET(self):
        type(self).calls += 1
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        type(self).requests.append((parsed.path, query))
        if parsed.path.endswith("/bytime"):
            body = json.dumps(
                {
                    "data": [
                        {
                            "dimensions": [{"name": "Android"}],
                            "metrics": [[11, 12, 13]],
                        }
                    ],
                    "time_intervals": [
                        ["2026-08-01", "2026-08-01"],
                        ["2026-08-02", "2026-08-02"],
                        ["2026-08-03", "2026-08-03"],
                    ],
                    "total_rows": 1,
                    "sampled": True,
                    "sample_share": 0.5,
                    "data_lag": 10,
                }
            ).encode()
        elif parsed.path.endswith("/drilldown"):
            offset = int(query.get("offset", ["1"])[0])
            all_rows = [
                {"dimension": {"name": "Android"}, "metrics": [21], "expand": True},
                {"dimension": {"name": "iOS"}, "metrics": [22], "expand": False},
                {"dimension": {"name": "Other"}, "metrics": [23], "expand": False},
            ]
            start = offset - 1
            page = all_rows[start : start + int(query.get("limit", ["2"])[0])]
            body = json.dumps({"data": page, "total_rows": 3, "sampled": False}).encode()
        else:
            offset = int(query.get("offset", ["1"])[0])
            all_rows = [
                {"dimensions": [{"name": "2026-08-01"}], "metrics": [11]},
                {"dimensions": [{"name": "2026-08-02"}], "metrics": [12]},
                {"dimensions": [{"name": "2026-08-03"}], "metrics": [13]},
            ]
            start = offset - 1
            page = all_rows[start : start + int(query.get("limit", ["2"])[0])]
            body = json.dumps({"data": page, "total_rows": 3, "sampled": False}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class ReportTest(unittest.TestCase):
    def setUp(self):
        Handler.calls = 0
        Handler.requests = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server = server
        self.thread = threading.Thread(target=server.serve_forever, daemon=True)
        self.thread.start()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def run_report(self, *arguments):
        output = Path(self.directory.name) / arguments[-1]
        env = {**os.environ, "APPMETRICA_OAUTH_TOKEN": "test-token", "APPMETRICA_ALLOW_TEST_URL": "1"}
        command = [
            sys.executable,
            str(SCRIPT),
            "--app-id",
            "1",
            "--metrics",
            "ym:ge:users",
            *arguments[:-1],
            "--output",
            str(output),
            "--base-url",
            f"http://127.0.0.1:{self.server.server_port}",
        ]
        result = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
        return result, output

    def test_table_pagination_starts_at_one(self):
        result, output = self.run_report(
            "--dimensions", "ym:ge:date", "--format", "csv", "--limit", "2", "table.csv"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary["rows"], 3)
        self.assertEqual(summary["requests"], 2)
        with output.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[-1]["ym:ge:users"], "13")
        self.assertEqual([query["offset"][0] for _path, query in Handler.requests], ["1", "3"])

    def test_drilldown_csv_uses_singular_dimension(self):
        result, output = self.run_report(
            "--dimensions", "ym:ge:operatingSystem", "--kind", "drilldown",
            "--format", "csv", "--limit", "2", "drilldown.csv"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        with output.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[0]["ym:ge:operatingSystem"], "Android")
        self.assertEqual(rows[0]["expand"], "True")

    def test_bytime_csv_is_long_and_not_paginated(self):
        result, output = self.run_report(
            "--dimensions", "ym:ge:operatingSystem", "--kind", "bytime",
            "--format", "csv", "--param", "group=day", "bytime.csv"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        with output.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1]["period_start"], "2026-08-02")
        self.assertEqual(rows[1]["ym:ge:users"], "12")
        self.assertNotIn("limit", Handler.requests[0][1])
        self.assertNotIn("offset", Handler.requests[0][1])

    def test_json_preserves_api_metadata(self):
        result, output = self.run_report("--kind", "bytime", "--format", "json", "report.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(output.read_text(encoding="utf-8"))
        self.assertTrue(payload["meta"]["sampled"])
        self.assertEqual(payload["meta"]["sample_share"], 0.5)
        self.assertEqual(len(payload["api_meta"]["time_intervals"]), 3)

    def test_sensitive_parameter_is_rejected(self):
        result, output = self.run_report("--param", "token=secret-value", "report.json")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(output.exists())
        self.assertNotIn("secret-value", result.stderr)


if __name__ == "__main__":
    unittest.main()
