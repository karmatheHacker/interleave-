"""Synthetic session-level checks. No transcript access."""

import json
import unittest

import numpy as np

import intensity
from frozen import A, B, BIN, CUTOFF


def fixture(n=60, calls=100, detected=(0, 2, 6)):
    sid = np.repeat(np.arange(n), calls)
    pos = np.tile(np.arange(calls), n)
    y = pos < np.array([0, 2, 6])[sid % 3]
    hit = pos < np.array(detected)[sid % 3]
    return dict(sid=sid, y=y, gap=np.where(hit, 30.0, 1.0), size=np.ones(len(sid)))


class IntensityTests(unittest.TestCase):
    def test_spearman_recomputes_tied_ranks_for_each_multiplicity(self):
        w = np.array(
            [[1, 1, 1, 1, 1], [2, 1, 0, 2, 0], [1, 0, 3, 0, 1], [5, 0, 0, 0, 0]]
        )
        x, y = np.array([0, 0, 1, 2, 4]), np.array([4, 3, 3, 1, 2])

        def ranks(v):
            return [sum(v < item) + 0.5 * sum(v == item) for item in v]

        result = intensity._spearman(x, y, w)
        for i, counts in enumerate(w[:-1]):
            a, b = (ranks(np.repeat(v, counts)) for v in (x, y))
            self.assertAlmostEqual(result[i], np.corrcoef(a, b)[0, 1])
        self.assertTrue(np.isnan(result[-1]))

    def test_bin_edges_and_inclusive_detection(self):
        np.testing.assert_equal(
            intensity._bins(np.array([0, BIN - 0.01, BIN])), [0, 1, 2]
        )
        data = fixture()
        # At input length one the rounded residual exactly equals the cutoff.
        boundary = A + B + CUTOFF
        self.assertEqual(boundary - (A + B), CUTOFF)
        data["gap"][data["y"]] = boundary
        result = intensity.analyze(data, 123)
        self.assertEqual(result["confusion_counts"], (np.eye(3) * 20).tolist())
        for key in ("rho", "rho_hour", "macro_f1"):
            self.assertEqual(result["point"][key], 1)
            self.assertEqual(result["ci95"][key], dict(low=1.0, high=1.0, valid=1000))
        json.dumps(result, allow_nan=False)

    def test_confusion_orientation_and_macro_f1(self):
        result = intensity.analyze(fixture(detected=(0, 6, 6)), 321)
        self.assertEqual(
            result["confusion_counts"], [[20, 0, 0], [0, 0, 20], [0, 0, 20]]
        )
        self.assertEqual(result["point"]["cm_loose_close"], 1 / 3)
        self.assertEqual(result["point"]["cm_close_loose"], 0)
        self.assertEqual(result["ci95"]["cm_loose_close"]["valid"], 1000)
        self.assertAlmostEqual(result["point"]["macro_f1"], (1 + 0 + 2 / 3) / 3)

    def test_hourly_rate_caps_each_gap_and_handles_zero_duration(self):
        data = fixture(detected=(0, 2, 2))
        data["gap"][data["sid"] % 3 == 0] = 0
        # Both remaining classes have two detections with equal capped time.
        for group, delay in ((1, 300), (2, 900)):
            mask = (data["sid"] % 3 == group) & (data["gap"] == 30)
            data["gap"][mask] = delay
        result = intensity.analyze(data, 10)
        self.assertEqual(result["sessions"], 60)
        self.assertEqual(result["hour_support"]["sessions"], 40)
        self.assertEqual(result["hour_support"]["status"], "ok")
        self.assertIsNone(result["point"]["rho_hour"])
        self.assertIsNotNone(result["point"]["rho"])
        data["gap"][data["sid"] % 3 == 1] = 0
        result = intensity.analyze(data, 10)
        self.assertEqual(result["hour_support"]["status"], "insufficient support")
        self.assertEqual(result["ci95"]["rho_hour"]["valid"], 0)

    def test_prefix_agreement_and_support_exclude_short_sessions(self):
        data = fixture()
        data = {k: v.reshape(60, -1).T.ravel() for k, v in data.items()}
        stability = intensity.analyze(data, 77)["stability"]
        for k, expected in [(10, 2 / 3), (25, 2 / 3), (50, 1), (100, 1)]:
            cell = stability[str(k)]
            self.assertEqual(cell["gaps"], k * 60)
            self.assertEqual(cell["point"]["agreement"], expected)
            self.assertEqual(cell["point"]["mean_detections"], 8 / 3)
            self.assertEqual(cell["ci95"]["agreement"]["valid"], 1000)
        short = fixture(calls=50)
        short["y"] = np.roll(short["y"], 12)
        limited = intensity.analyze(short, 77)["stability"]
        self.assertEqual(limited["100"]["sessions"], 0)
        self.assertEqual(limited["10"]["positives"], 0)
        self.assertIsNone(limited["10"]["point"]["agreement"])

    def test_underpowered_or_undefined_is_na(self):
        for n in (0, 29):
            result = intensity.analyze(fixture(n=n), 123)
            self.assertTrue(all(v is None for v in result["point"].values()))
            self.assertIsNone(result["confusion_counts"])
        data = fixture()
        data["y"] = data["sid"] % 2 == 0
        data["gap"][:] = 1
        result = intensity.analyze(data, 123)
        self.assertEqual(result["status"], "ok")
        self.assertIsNone(result["point"]["macro_f1"])
        self.assertIsNone(result["point"]["rho"])
        data["gap"][0] = np.nan
        with self.assertRaises(ValueError):
            intensity.analyze(data, 123)
