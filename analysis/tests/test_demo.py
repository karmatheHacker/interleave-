"""Check that the offline replay uses only sealed, correctly paired cases."""

import csv
from datetime import datetime
import io
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import demo
from frozen import A, B


ROOT = Path(__file__).resolve().parents[1]


class ReplayTests(unittest.TestCase):
    def test_every_clock_and_revealed_line_matches_the_csv(self):
        report = json.loads((ROOT / "extension.json").read_text())["controls"]
        csv_text = (ROOT / "dataset.csv").read_text(encoding="utf8")
        rows = list(csv.DictReader(io.StringIO(csv_text.split("\n", 1)[1])))
        replay = demo.replay_data()
        self.assertEqual(replay["fit"], [A, B])
        self.assertEqual(replay["padding"] * 1000, report["padded_ms"])
        self.assertEqual(len(replay["pairs"]), report["pairs"])
        seen = []
        for pair in replay["pairs"]:
            call = pair["call"]
            self.assertEqual(len(pair["chars"]), replay["calls"])
            self.assertLess(*pair["modes"][0]["lines"])
            ids = set()
            for padded, mode in enumerate(pair["modes"]):
                for letter, line in zip("AB", mode["lines"], strict=True):
                    row = rows[line - 3]  # File lines 1 and 2 are canary and header.
                    ids.add(row["pair"])
                    seen.append(line)
                    outside = letter == pair["outside"]
                    self.assertEqual(row["changed_without_override"], str(int(outside)))
                    self.assertEqual(row["actor_type"], "6" if outside else "1")
                    self.assertEqual(row["scenario"] == "F", bool(padded))
                    self.assertEqual(int(row["decision_call"]), call)
                    self.assertEqual(json.loads(row["input_chars"]), pair["chars"])
                    self.assertEqual(json.loads(row["gap_ms"]), mode["gaps"])
                    self.assertEqual(row["timestamp"], mode["action"])
                    observed = mode["read" if outside else "action"]
                    self.assertEqual(observed, row["earliest_visible_at"])
                gap = datetime.fromisoformat(mode["action"]) - datetime.fromisoformat(
                    mode["read"]
                )
                self.assertEqual(
                    round(gap.total_seconds() * 1000), mode["gaps"][call - 1]
                )
            self.assertEqual(len(ids), 1)
        self.assertCountEqual(seen, range(3, len(rows) + 3))

    def test_unverified_csv_is_rejected(self):
        with patch("demo.sha256") as digest:
            digest.return_value.hexdigest.return_value = "mismatch"
            with self.assertRaisesRegex(ValueError, "verified synthetic"):
                demo.render()

    def test_portable_controls_and_readable_fallback(self):
        html = demo.render()
        self.assertEqual(demo.render(), html)
        self.assertNotRegex(html, r"(?i)https?://|<script|<iframe|on(click|load)=")
        embedded = re.search(r'<template id="lab-data">(.*?)</template>', html)
        self.assertEqual(json.loads(embedded[1]), demo.replay_data())
        self.assertIn('id="lab-static"', html)
        self.assertIn('id="lab-live" hidden', html)
        self.assertIn('id="lab-seek"', html)
        self.assertIn('type="range"', html)
        self.assertIn('role="status"', html)
        ids = re.findall(r'\bid="([^"]+)"', html)
        self.assertEqual(len(set(ids)), len(ids))
        for name in ids:
            self.assertTrue(name.startswith("lab-"))
