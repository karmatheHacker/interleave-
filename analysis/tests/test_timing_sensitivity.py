"""Synthetic cohort, relabeling and timing regression checks."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch

import cohort
import metrics
from timing_sensitivity import markdown, robustness
from traces import Row


FROZEN = metrics.Fit(a=0, b=1, cutoff=50, kept=20)
PILOT_ID = min(cohort.PILOT) + "-synthetic"
PARTIAL_ID = cohort.PARTIAL + "-synthetic"


def example():
    # A notification-only gap becomes negative. In the mixed gap, the later
    # human delivery has no known queue lag and sets the new padding floor.
    rows = [
        Row("A", "test", 1, "", None, None, 5, None, None),
        Row("A", "test", 2, "", 2, 0, 1, 0, None, 0, 0, None),
        Row("A", "test", 3, "", 10, 1, 8, 1, 1, 0, 0, None),
        Row("A", "test", 4, "", 10, 1, 1, 1, 2, 1, None, 9),
    ]
    return {
        "dev": {"D": []},
        "test": {
            "A": rows,
            PILOT_ID: [replace(rows[1], session_id=PILOT_ID, gap_s=200)],
            PARTIAL_ID: [replace(rows[3], session_id=PARTIAL_ID, gap_s=300)],
            "B": [],
        },
    }


class SensitivityTests(unittest.TestCase):
    @patch.object(metrics, "DRAWS", 24)
    def test_same_original_fit_rows_and_draws(self):
        data = example()
        with patch.object(metrics, "fit", side_effect=AssertionError("unexpected fit")):
            expected, _, _ = metrics.analyze(data["test"], "test", FROZEN)
            result = robustness(data, FROZEN)
        self.assertEqual(data, example())
        for key, value in expected.items():
            self.assertEqual(result["all"]["label"][key], value)
        self.assertEqual(result["all"]["label_v2"]["counts"]["sessions"], 4)
        self.assertEqual(result["all"]["label_v2"]["counts"]["label1"], 2)
        original = result["never"]["label"]
        refined = result["never"]["label_v2"]
        for variant in (original, refined):
            self.assertEqual(variant["counts"]["sessions"], 2)
            self.assertEqual(variant["counts"]["sessions_with_gaps"], 1)
            self.assertEqual(variant["counts"]["unanchored"], 1)
            self.assertEqual(variant["counts"]["gaps"], 3)
            self.assertIsNone(variant["fit_ci95"])
        self.assertEqual(original["counts"]["typed_ahead"], 2)
        self.assertEqual(original["counts"]["label1"], 2)
        self.assertEqual(refined["counts"]["typed_ahead"], 0)
        self.assertEqual(refined["counts"]["unknown_queue"], 1)
        self.assertEqual(refined["counts"]["label1"], 1)
        self.assertEqual(original["hypotheses"], dict(H1=False, H2=True, H3=True))
        self.assertEqual(refined["hypotheses"], dict(H1=True, H2=False, H3=True))
        p = refined["point"]
        self.assertEqual(p["gap_auroc"], 0.75)
        self.assertEqual(p["residual_auroc"], 1)
        for target in metrics.TARGETS:
            self.assertEqual(p[f"gap_precision_{target}"], 0.5)
            self.assertEqual(p[f"residual_precision_{target}"], 1)
        self.assertEqual(p["label0_under_10"], 0.5)
        self.assertEqual(p["label1_under_10"], 0)
        self.assertEqual(p["original_s"], 12)
        self.assertEqual(p["reply_q05_s"], 9)
        self.assertEqual(p["reply_floor_ratio"], 19 / 12)
        self.assertEqual(p["reply_sample_ratio"], 19 / 12)
        ci = refined["ci95"]["delta_precision_90"]
        self.assertGreater(ci["valid"], 0)
        self.assertLess(ci["valid"], metrics.DRAWS)
        self.assertEqual((ci["low"], ci["high"]), (0.5, 0.5))
        report = "\n".join(markdown(json.loads(json.dumps(result, allow_nan=False))))
        self.assertIn("| Never | Refined | 2 | 1 | 1 / 3 | 0.750 / 1.000 |", report)
        self.assertIn("+50.00 pp (met)", report)
        self.assertIn("Few positive", report)
        self.assertIn("[results.json](results.json)", report)

    @patch.object(metrics, "DRAWS", 4)
    def test_undefined_single_class_and_empty_subset(self):
        data = example()
        data["test"] = {PILOT_ID: data["test"][PILOT_ID]}
        result = robustness(data, FROZEN)
        for group in ("all", "never"):
            for variant in result[group].values():
                self.assertIsNone(variant["point"]["gap_auroc"])
                self.assertEqual(variant["ci95"]["gap_auroc"]["valid"], 0)
                self.assertEqual(
                    variant["hypotheses"], dict.fromkeys(("H1", "H2", "H3"))
                )
        self.assertEqual(result["never"]["label"]["counts"]["sessions"], 0)
        self.assertIn("NA (undefined)", "\n".join(markdown(result)))
        json.dumps(result, allow_nan=False)

    def test_missing_refined_delivery_time_is_an_error(self):
        data = example()
        rows = data["test"]["A"]
        rows[-1] = replace(rows[-1], reply_v2_s=None)
        with self.assertRaises(ValueError):
            robustness(data, FROZEN)
