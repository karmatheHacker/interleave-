"""Exercise the three-way renderer with aggregate fixtures only."""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from cohort_report import render


class CohortReportTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "evidence.json"
        saved = json.loads(path.read_text(encoding="utf8"))["fresh"]
        self.first = {
            k: saved[k] for k in ("primary", "refined", "intensity", "strata")
        }
        self.second = deepcopy(self.first)
        self.pool = deepcopy(self.first)
        for rule in ("primary", "refined"):
            for key in ("sessions", "positives", "gaps"):
                self.pool[rule][key] *= 2

    def test_columns_preserve_saved_estimates(self):
        text = render(self.first, self.second, self.pool)
        for part in ("registered primary", "Cohort 2, new", "Pooled, descriptive"):
            self.assertIn(part, text)
        for line in text.splitlines():
            if line.startswith("|"):
                self.assertEqual(line.count("|"), 5)
        for rule in ("primary", "refined"):
            gain = 100 * self.first[rule]["point"]["delta_precision_90"]
            self.assertIn(f"{gain:+.1f}", text)
        for name in self.first["strata"]:
            if name.startswith(("repo/", "contributor/")):
                self.assertNotIn(name, text)

    def test_new_support_and_incomplete_draws(self):
        tables = [x["strata"] for x in (self.first, self.second, self.pool)]
        for s in tables:
            s["length/short"] = {**s["task/fix"], "sessions": 30, "positives": 50}
        tables[0]["length/short"]["positives"] = 49
        tables[1]["length/short"]["sessions"] = 29
        tables[2]["length/short"]["ci95"]["residual_auroc"]["valid"] = 999
        tables[1]["task/new"] = tables[1]["task/fix"]
        tables[2]["task/new"] = tables[2]["task/fix"]
        text = render(self.first, self.second, self.pool)
        self.assertIn("Reference | task/new | length/short, task/new |", text)
        self.assertIn("| task/new | Absent |", text)
        self.assertIn("NA (999 valid)", text)

    def test_reject_inconsistent_pool(self):
        self.pool["refined"]["positives"] += 1
        with self.assertRaisesRegex(ValueError, "pooled refined positives"):
            render(self.first, self.second, self.pool)
