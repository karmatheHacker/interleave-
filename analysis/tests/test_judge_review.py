"""Private review mechanics on fixtures only. No provider requests or trace access."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import load_workbook
import judge_review as jr
from source import CANARY


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "review.xlsx"
        self.items = [
            jr.display(
                dict(
                    objectives=json.dumps([f"goal {i}"]),
                    observed_calls=json.dumps(
                        [dict(tool="Read", input="=dangerous()")]
                    ),
                    judgment="answer-marker",
                    branch="secret-branch",
                    unit="private-unit",
                )
            )
            for i in range(jr.N)
        ]
        self.verdicts = ["no"] * jr.N

    def run_review(self):
        out = StringIO()
        with (
            patch.object(jr, "load_draw", return_value=(self.items, self.verdicts)),
            redirect_stdout(out),
        ):
            jr.review(self.path)
        return out.getvalue()

    def test_actual_selection_order_and_zero_based_samples(self):
        units = [dict(id=f"{i:064x}", control=2) for i in range(6)]
        rows = sorted(
            [
                dict(
                    unit=u["id"][:12],
                    key=jr.rank("review-" + b, u["id"], n),
                    branch=b,
                    sample=str(n + 1),
                    judgment="no",
                    hand_rating="",
                )
                for u in units
                for b in ("A", "C", "control")
                for n in range(3)
            ],
            key=lambda r: r["key"],
        )[:40]
        jr.check_sample(rows, units)
        for k in ("key", "unit", "sample", "branch", "hand_rating", "judgment"):
            with self.subTest(field=k), self.assertRaises(ValueError):
                jr.check_sample([{**rows[0], k: "bad"}, *rows[1:]], units)
        with self.assertRaises(ValueError):
            jr.check_sample(rows[::-1], units)

    def test_no_hidden_answers_links_or_formulas_in_evidence(self):
        self.run_review()
        with ZipFile(self.path) as archive:
            for name in archive.namelist():
                contents = archive.read(name)
                for key in (
                    b"answer-marker",
                    b"secret-branch",
                    b"private-unit",
                    b"externalLink",
                    b'TargetMode="External"',
                ):
                    self.assertNotIn(key, contents)
        book = load_workbook(self.path)
        self.addCleanup(book.close)
        self.assertEqual(book.sheetnames, ["Review"])
        sheet = book.active
        self.assertEqual(sheet[f"A{jr.FIRST + jr.N}"].value, CANARY)
        self.assertEqual(sheet["C6"].data_type, "s")
        self.assertTrue(sheet.protection.sheet)
        self.assertFalse(sheet["D6"].protection.locked)
        self.assertEqual(
            [c.coordinate for row in sheet for c in row if c.data_type == "f"], ["D1"]
        )
        self.assertTrue(all(sheet[f"D{i}"].value is None for i in range(6, 46)))

    def test_partial_preserved_complete_score_is_idempotent(self):
        self.assertIn("0 of 40", self.run_review())
        book = load_workbook(self.path)
        self.addCleanup(book.close)
        for i in range(6, 45):
            book.active[f"D{i}"] = "NO"
        book.save(self.path)
        original = self.path.read_bytes()
        self.assertIn("39 of 40", self.run_review())
        self.assertEqual(original, self.path.read_bytes())
        self.assertFalse(list(self.path.parent.glob("agreement-*.json")))
        book.active["D45"] = "partly"
        book.save(self.path)
        self.assertIn("39/40", self.run_review())
        self.assertIn("39/40", self.run_review())
        (out,) = self.path.parent.glob("agreement-*.json")
        data = json.loads(out.read_bytes())
        self.assertEqual(data["human_rows_model_columns"]["partly"]["no"], 1)
        self.assertEqual(data["disagreement_cases"], [40])
        self.assertNotIn("goal", out.read_text())
        self.assertEqual(data["canary"], CANARY)

    def test_changed_evidence_or_invalid_rating_cannot_score(self):
        self.run_review()
        original = self.path.read_bytes()
        for cell, value in [
            ("B7", "swapped"),
            ("C6", "altered"),
            ("A15", "02"),
            ("D9", "maybe"),
            ("D9", '="yes"'),
        ]:
            with self.subTest(cell=cell, value=value):
                self.path.write_bytes(original)
                book = load_workbook(self.path)
                book.active[cell] = value
                book.save(self.path)
                book.close()
                with self.assertRaises(ValueError):
                    self.run_review()
                self.assertFalse(list(self.path.parent.glob("agreement-*.json")))

    def test_frozen_source_drift(self):
        f = self.path.with_suffix(".csv")
        f.write_text(CANARY, encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            jr.frozen(f, jr.SAMPLE_SHA)
