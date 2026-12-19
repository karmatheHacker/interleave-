"""Synthetic offline tests. Never inspect the inference cache or real traces."""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from source import CANARY
from variant_review import export


def fixtures():
    rows = []
    for y in (0, 1):
        for i in range(31):
            score = 0.0 if i == 0 else 0.5 if i <= 15 else 1.0
            verdict = {0.0: "yes", 0.5: "partly", 1.0: "no"}[score]
            samples = [
                dict(objectives=[f"Objective {n}"], verdict=verdict) for n in (1, 2, 3)
            ]
            rows.append(
                dict(
                    session_id=f"session-{y}",
                    call_index=i + 1,
                    label_v2=y,
                    history="EARLY_RESULT fake@example.org </script><img src=x>",
                    window=[
                        dict(tool="Read", input="fake@example.org", extra="HIDDEN")
                    ],
                    v2=score,
                    v2_samples=samples,
                    v2_strong=score,
                    v2_strong_samples=samples,
                    v3=2 * score,
                    v3_samples=[
                        dict(
                            rating=int(2 * score),
                            source="tool_result",
                            quote=f"Quotation {n} fake@example.org",
                            quote_verified=False,
                        )
                        for n in (1, 2, 3)
                    ],
                    prompt="HIDDEN",
                )
            )
    return rows


class VariantReviewTests(unittest.TestCase):
    def test_seeded_balanced_sampling_redistributes_scarce_scores(self):
        rows = fixtures()
        with TemporaryDirectory() as folder:
            cases = export("v2", rows, folder)
            self.assertEqual(cases, export("v2", rows[::-1], folder))
            changed = export("v2", rows, Path(folder) / "other", seed=17)
            self.assertNotEqual(cases, changed)
        self.assertEqual(len(cases), 40)
        self.assertEqual(len({(x["session_id"], x["call_index"]) for x in cases}), 40)
        for y in (0, 1):
            counts = Counter(x["score"] for x in cases if x["label_v2"] == y)
            self.assertEqual(counts[0], 1)
            self.assertEqual(sorted(counts.values()), [1, 9, 10])
        for x in cases:
            self.assertEqual(x["objectives"], [f"Objective {x['sample']}"])
            self.assertNotIn("history", x)
            self.assertIsNone(x["human_rating"])

    def test_canaries_redaction_and_inert_embedding(self):
        with TemporaryDirectory() as folder:
            for variant in ("v2", "v2_strong", "v3"):
                cases = export(variant, fixtures(), folder)
                path = Path(folder) / f"{variant}_review.jsonl"
                local = path.read_text(encoding="utf8")
                page = path.with_suffix(".html").read_text(encoding="utf8")
                self.assertEqual([json.loads(s) for s in local.splitlines()], cases)
                self.assertTrue(all(x["canary"] == CANARY for x in cases))
                for data in (local, page):
                    self.assertIn(CANARY, data)
                    self.assertNotIn("fake@example.org", data)
                    self.assertNotIn("HIDDEN", data)
                    self.assertEqual("EARLY_RESULT" in data, variant == "v3")
                self.assertIn("connect-src 'none'", page)
                self.assertNotIn("innerHTML", page)
                self.assertEqual(page.count("</script>"), 2)
                self.assertNotIn("<img", page)
                embedded = page.split('type="application/json">')[1].split("</script>")[
                    0
                ]
                self.assertEqual(json.loads(embedded), cases)
                if variant == "v3":
                    for x in cases:
                        self.assertFalse(x["quote_verified"])
                        self.assertEqual(x["quote"], f"Quotation {x['sample']} [EMAIL]")
                        self.assertNotIn("objectives", x)

    def test_annotations_survive_rebuild_and_invalid_frames_fail_closed(self):
        rows = fixtures()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "v3_review.jsonl"
            for invalid in (rows[:35], rows + [rows[0]], [dict(rows[0], v3=None)]):
                with self.assertRaises(ValueError):
                    export("v3", invalid, folder)
                self.assertFalse(path.exists())
            cases = export("v3", rows, folder)
            cases[0]["human_rating"] = 0
            annotated = "".join(json.dumps(x) + "\n" for x in cases)
            path.write_text(annotated, encoding="utf8")
            self.assertEqual(export("v3", rows, folder), cases)
            with self.assertRaises(ValueError):
                export("v3", rows, folder, seed=42)
            self.assertEqual(path.read_text(encoding="utf8"), annotated)
