#!/usr/bin/env python3

import json
import tempfile
import unittest
from pathlib import Path

from compare_periods import compare


class ComparePeriodsTest(unittest.TestCase):
    def write_export(self, root: Path, name: str, totals: list[object]) -> Path:
        path = root / name
        path.write_text(
            json.dumps(
                {
                    "data": [],
                    "api_meta": {
                        "query": {"metrics": ["m:users", "m:crashes", "m:new"]},
                        "totals": totals,
                    },
                }
            ),
            encoding="utf-8",
        )
        return path

    def test_percent_new_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            current = self.write_export(root, "current.json", [120, None, 5])
            previous = self.write_export(root, "previous.json", [100, 10, 0])
            rows = compare(current, previous)

        self.assertEqual(rows[0]["delta_pct"], 20.0)
        self.assertEqual(rows[1]["status"], "no_data")
        self.assertEqual(rows[2]["status"], "new")


if __name__ == "__main__":
    unittest.main()
