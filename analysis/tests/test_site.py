"""Offline checks for the generated research page, with no site build required."""

import json
from pathlib import Path
import re
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
# Python imports its own site module during startup.
render = runpy.run_path(str(ROOT / "site.py"))["render"]


class ResearchPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "evidence.json").read_text(encoding="utf-8"))
        cls.page = render(cls.data)

    def test_portable_links_and_no_third_party_assets(self):
        self.assertEqual(self.page, render(self.data))
        self.assertIn(self.data["canary"], self.page)
        self.assertIn("default-src 'none'", self.page)
        from base64 import b64encode
        from hashlib import sha256

        self.assertNotRegex(
            self.page,
            r'(?i)(?:src|href)="https?://|<script[^>]*src=|<iframe|github\.com|fetch\(',
        )
        self.assertIn("font-src data:", self.page)
        self.assertNotIn("script-src 'unsafe-inline'", self.page)
        scripts = re.findall(r"<script>(.*?)</script>", self.page, re.S)
        self.assertEqual(len(scripts), 7)
        self.assertIn('worker-src blob:',self.page)
        self.assertEqual(self.page.count('data:image/webp;base64,'),4)
        self.assertEqual(self.page.count('data:font/woff2;base64,'),5)
        self.assertLess(len(self.page.encode()), 6_000_000)
        for js in scripts:
            self.assertIn(
                "sha256-" + b64encode(sha256(js.encode()).digest()).decode(), self.page
            )
        links = re.findall(r'href="([^"]+)"', self.page)
        ids = re.findall(r'\bid="([^"]+)"', self.page.split("<script>")[0])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(link[1:] in ids for link in links if link.startswith("#")))
        self.assertEqual(
            {link for link in links if not link.startswith("#")},
            {"../explorer.html", "../paper/report.pdf", "../paper/card.pdf"},
        )

    def test_only_published_aggregates(self):
        fresh = self.data["fresh"]
        for rule in ("primary", "refined"):
            row = fresh[rule]
            self.assertIn(f"{row['positives']:,} positive gaps", self.page)
            for key in ("gap_precision_90", "residual_precision_90"):
                ci = row["ci95"][key]
                self.assertIn(f"{row['point'][key]:.1%}", self.page)
                self.assertIn(f"[{ci['low']:.1%}, {ci['high']:.1%}]", self.page)
            self.assertIn(f"{100 * row['point']['delta_precision_90']:+.1f}", self.page)
        for row in self.data["robustness"]["cells"]:
            if row["scenario"] in ("budget/120s", "padding/length_aware"):
                self.assertIn(f"{row['point']['cost']:.2f}×", self.page)
                self.assertIn(f"{row['point']['residual_auroc']:.3f}", self.page)
        for name in fresh["strata"]:
            if name.startswith(("repo/", "contributor/")):
                self.assertNotIn(name.split("/", 1)[1], self.page)
        for digest in fresh["provenance"]["transcript_sha256"]:
            self.assertNotIn(digest, self.page)

    def test_keyboard_and_accessible_content(self):
        self.assertIn("prefers-reduced-motion:reduce", self.page)
        self.assertIn(":focus-visible", self.page)
        self.assertIn('href="#main"', self.page)
        self.assertIn(
            '<figure class="stage" aria-labelledby="diagram-title diagram-description"', self.page
        )
        for name in ("original", "stricter"):
            self.assertIn(f'<label for="{name}">', self.page)
            self.assertIn(f"#{name}:checked", self.page)
        self.assertEqual(self.page.count("<details><summary>"), 7)
        self.assertIn("unmeasured", self.page)
        self.assertIn("Future work", self.page)
        for name in (
            "flight",
            "garden",
            "motion",
            "lab-pair",
            "lab-pad",
            "lab-tie",
            "lab-remove",
        ):
            self.assertIn(f'id="{name}"', self.page)
        self.assertIn('href="#lab"', self.page)
