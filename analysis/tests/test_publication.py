"""Saved aggregate evidence must agree across all publication surfaces."""

import unittest
from unittest.mock import patch

import challenge
import evidence_report
import paper
import stress


class PublicationTests(unittest.TestCase):
    def test_release_reconciles_enrollment_and_observation_grids(self):
        from release_check import validate

        for section, key, bad in (
            ("provenance", "cohort", "bad digest"),
            ("provenance", "maximum_per_contributor", 6),
            ("provenance", "unvisited", -1),
            ("primary", "gaps", 1),
            ("refined", "sessions", 0),
        ):
            data = challenge.load()
            data["fresh"][section][key] = bad
            with self.assertRaises(ValueError, msg=key):
                validate(data)
        data = challenge.load()
        data["robustness"]["cells"].pop()
        with self.assertRaisesRegex(ValueError, "perturbation"):
            validate(data)

    def test_no_partial_intervals_or_incorrect_denominators(self):
        from release_check import validate

        data = challenge.load()
        data["fresh"]["primary"]["ci95"]["gap_auroc"]["valid"] = 999
        with self.assertRaisesRegex(ValueError, "incomplete interval"):
            validate(data)
        data = challenge.load()
        data["fresh"]["primary"]["point"]["reply_floor_ratio"] += 0.1
        with self.assertRaisesRegex(ValueError, "cost denominator"):
            validate(data)

    def test_complete_grid_and_support(self):
        payload = challenge.load()
        evidence_report.check(payload)
        study = payload["stress"]
        for c in study["cells"]:
            self.assertEqual(c["failure"], paper.failure(c))
            if c["status"] != "ok":
                self.assertTrue(all(v is None for v in c["point"].values()))
        for sensor, metrics in study["worst"].items():
            for key, scenario in metrics.items():
                self.assertEqual(stress._worst(study["cells"], sensor, key), scenario)

    def test_single_class_draw_excluded_in_all_renderers(self):
        payload = challenge.load()
        row = next(c for c in payload["stress"]["cells"] if c["status"] == "ok")
        key = row["score"] + "_auroc"
        row["ci95"][key]["valid"] = 999
        with patch.object(stress, "plot"):
            challenge.certify(payload["stress"])
        self.assertEqual(row["ci95"][key]["valid"], 999)
        self.assertEqual(row["failure"], "NA")
        self.assertEqual(evidence_report.metric(row, key), "NA")
        self.assertEqual(paper.failure(row), "NA")

    def test_refuse_bad_seed_duplicate_or_unsupported_evidence(self):
        for problem in ("wrong seed", "duplicate", "insufficient"):
            payload = challenge.load()
            rows = payload["stress"]["cells"]
            if problem == "wrong seed":
                payload["stress"]["seed"] += 1
            elif problem == "duplicate":
                rows[1] = rows[0]
            else:
                next(c for c in rows if c["status"] == "ok")["sessions"] = 1
            with self.assertRaises(ValueError, msg=problem):
                evidence_report.check(payload)

    def test_exposure_derived_without_held_out_outcomes(self):
        self.assertEqual(challenge.exposure(), challenge.load()["exposure"])
