"""Markdown publication checks on saved aggregates only. No log or model access."""

import json
from pathlib import Path
import unittest

from evidence_report import metric, replication


class FreshReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "evidence.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        cls.fresh = data["fresh"]
        cls.robust = data["robustness"]
        cls.text = "\n".join(replication(data))

    def test_sampling_and_privacy(self):
        audit = self.fresh["provenance"]
        for field in (
            "metadata",
            "candidate_pool",
            "checked",
            "unvisited",
            "positives_typed_ahead",
            "positives_unknown_lag",
        ):
            self.assertIn(f"{audit[field]:,}", self.text)
        for key, count in audit["diagnostics"].items():
            self.assertIn(f"| `{key}` | {count:,} |", self.text)
        self.assertIn("transcripts1/", self.text)
        self.assertNotIn("repo/", self.text)
        self.assertNotIn("contributor/", self.text)
        self.assertFalse(any(h in self.text for h in audit["transcript_sha256"]))

    def test_group_scores_and_exclusion_precision(self):
        for name, g in self.fresh["strata"].items():
            if name.startswith(("repo/", "contributor/")):
                continue
            keys = [
                "gap_auroc",
                "residual_auroc",
                "gap_precision_90",
                "residual_precision_90",
                "delta_precision_90",
            ]
            self.assertIn(" | ".join(metric(g, k) for k in keys), self.text)
        for g in self.fresh["logo"].values():
            for key in ("drop_auroc", "drop_precision_90"):
                value = g["point"].get(key)
                if value is not None:
                    ci = g["ci95"][key]
                    self.assertIn(
                        f"{value:.5f} [{ci['low']:.5f}, {ci['high']:.5f}]", self.text
                    )
        self.assertIn(self.fresh["worst"], self.text)

    def test_matrix_denominator_and_stability(self):
        t = self.fresh["intensity"]
        self.assertIn(self.fresh["worst_intensity"], self.text)
        for i, truth in enumerate(t["bins"]):
            for j, pred in enumerate(t["bins"]):
                share = metric(t, f"cm_{truth}_{pred}")
                count = t["confusion_counts"][i][j]
                self.assertIn(f"{count} · {share}", self.text)
        for g in t["stability"].values():
            self.assertIn(metric(g, "agreement"), self.text)
            self.assertIn(metric(g, "mean_detections"), self.text)

    def test_sensor_and_perturbation_boundaries(self):
        summary = self.text.split("#### Sensor comparison")[1].split(
            "![Perturbation results]"
        )[0]
        for sensor in ("S1", "S2", "S3", "S4"):
            self.assertIn(f"{sensor}/1ms", summary)
        for family, reports in self.robust["extrema"].items():
            for k in ("auroc", "precision_90"):
                key = ("gap_" if family.startswith("resolution_") else "residual_") + k
                first = reports[key]["first_failure"]
                if first:
                    self.assertIn(first, summary)
                if family == "pair":
                    for name in reports[key]["worst_ties"]:
                        self.assertIn(
                            "Lowest "
                            + ("AUROC" if k == "auroc" else "P90")
                            + " · "
                            + name,
                            summary,
                        )

    def test_partial_receipt_and_minimal_metadata(self):
        small = dict(
            self.fresh, provenance=dict(eligible=60, projects=60, contributors=60)
        )
        for robust in (None, {"cells": []}):
            lines = replication(dict(fresh=small, robustness=robust))
            text = "\n".join(lines)
            self.assertIn("reply_floor_ratio", text)
            self.assertIn("model/opus", text)
            self.assertNotIn("repo/", text)
            self.assertIn("No saved fresh perturbation", text)
            self.assertNotIn("figures/robustness.png", text)
