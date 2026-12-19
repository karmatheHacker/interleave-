"""Synthetic dev cohorts only."""

import json
import unittest
from unittest.mock import patch

from compare_metrics import compare


def row(sid, i, y, score, typed=None):
    return dict(
        session_id=sid,
        call_index=i,
        label_v2=y,
        label=y,
        typed_ahead_v2=typed,
        piloted=int(sid == "pilot"),
        partially_read=int(sid == "partial"),
        residual=i / 10,
        v1=score,
        v2=score,
        v3=3 - score,
        v2_strong=score,
    )


@patch("compare_metrics.never", new=lambda sid: sid.startswith("new"))
class ComparisonTests(unittest.TestCase):
    def test_paired_scores_both_labels_and_empty_never_sessions(self):
        rows = [
            row("new", 1, 1, 1),
            row("new", 2, 0, 0),
            row("pilot", 1, 0, 1),
            row("partial", 1, 0, 1),
        ]
        rows[2]["label"] = 1
        variants = ["v1", "v2", "v3", "v2_strong"]
        out = compare(rows, ["new", "new_empty", "pilot", "partial"], variants, draws=8)
        json.dumps(out, allow_nan=False)
        refined = out["all"]["label_v2"]
        for v in variants:
            self.assertEqual(refined[v]["counts"]["label1"], 1)
            self.assertEqual(out["all"]["label"][v]["counts"]["label1"], 2)
            never = out["never"]["label_v2"][v]["counts"]
            self.assertEqual((never["sessions"], never["sessions_with_rows"]), (2, 1))
            self.assertEqual(never["rows"], 2)
            for name in ("residual", "surprise", "combined"):
                for stat in ("auroc", "precision_90", "precision_80", "precision_60"):
                    key = f"{name}_{stat}"
                    self.assertIn(key, refined[v]["point"])
                    self.assertIn("valid", refined[v]["ci95"][key])
                self.assertIn(name, refined[v]["distributions"])
        self.assertEqual(refined["v1"], refined["v2_strong"])
        self.assertEqual(refined["v1"]["point"]["surprise_auroc"], 2 / 3)
        self.assertEqual(refined["v3"]["point"]["surprise_auroc"], 1 / 3)
        self.assertEqual(refined["v1"]["cross_label_ties"]["surprise"], 2)
        dist = refined["v1"]["distributions"]
        neg = dist["surprise"]["0"]
        self.assertEqual(neg["frequencies"], [[0, 1], [1, 2]])
        self.assertEqual((neg["tied_rows"], neg["tied_pairs"]), (2, 1))
        self.assertEqual((neg["q25"], neg["median"], neg["q75"]), (0.5, 1, 1))
        self.assertEqual(dist["residual"]["0"]["values"], [0.1, 0.1, 0.2])
        self.assertEqual(len(dist["combined"]["0"]["values"]), 3)

    def test_typed_sensitivity_freezes_full_cutoff_and_uses_distinct_controls(self):
        # Nine of ten positives score one. The typed-only lower tail would
        # incorrectly give full sensitivity if its cutoff were optimized again.
        rows = [
            row("new", 1, 1, 0, 1),
            row("new", 2, 1, 1, 1),
            row("new", 3, 0, 1),
            row("new", 4, 1, 1, 0),
            row("pilot", 8, 0, 2),
        ] + [row("pilot", i, 1, 1) for i in range(1, 8)]
        out = compare(rows, ["new", "pilot"], ["v1"], draws=6)
        typed = out["typed_ahead"]
        self.assertEqual((typed["n"], typed["sessions"], typed["negatives"]), (2, 1, 1))
        self.assertEqual([r["v1"] for r in typed["calls"]], [0, 1])
        raw = typed["variants"]["v1"]
        self.assertEqual(
            (raw["threshold"], raw["hits"], raw["sensitivity"]), (1, 1, 0.5)
        )
        self.assertEqual(raw["ci95"], dict(low=0.5, high=0.5, valid=6))
        self.assertNotIn("auroc", raw)
        comparison = typed["comparison"]["v1"]
        self.assertEqual(comparison["counts"]["rows"], 3)
        self.assertEqual(comparison["point"]["surprise_auroc"], 0.25)
        self.assertEqual(comparison["point"]["surprise_threshold_90"], 0)

    def test_no_typed_calls_or_no_same_session_control(self):
        for typed in (None, 1):
            rows = [row("new", 1, 1, 2, typed), row("pilot", 1, 0, 0)]
            out = compare(rows, ["new", "pilot"], ["v3"], draws=3)
            calls = out["typed_ahead"]
            self.assertEqual(calls["negatives"], 0)
            self.assertEqual(calls["variants"]["v3"]["sensitivity"], typed)
            matched = calls["comparison"]["v3"]
            self.assertIsNone(matched["point"]["surprise_auroc"])
            self.assertEqual(matched["ci95"]["surprise_auroc"]["valid"], 0)
            self.assertIsNone(out["never"]["label"]["v3"]["logistic"])
            json.dumps(out, allow_nan=False)
