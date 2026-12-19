"""Reference checks against the original direct estimator on toy clusters."""

import unittest
import numpy as np
import evidence
from metrics import rank_stats


class EvidenceTests(unittest.TestCase):
    def test_ties_and_cluster_multiplicities(self):
        rng = np.random.default_rng(88)
        sid = np.repeat(np.arange(37), rng.integers(2, 18, 37))
        y = rng.integers(2, size=len(sid))
        score = rng.integers(0, 6, len(sid))
        reps = evidence.weights(37, 55)
        result = evidence.evaluate(
            sid,
            y,
            {"gap": score, "residual": score},
            seed=55,
            cost=(score, score * (2 - y)),
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["point"]["cost"], 2.0)
        self.assertEqual(result["point"]["delta_precision_90"], 0.0)
        direct = []
        for w in reps:
            ix = np.repeat(np.arange(len(sid)), w[sid])
            direct.append(rank_stats(score[ix], y[ix]))
        for k in ("auroc", "precision_90", "precision_80", "precision_60"):
            v = [x[k] for x in direct]
            self.assertAlmostEqual(result["point"]["gap_" + k], v[0])
            interval = result["ci95"]["gap_" + k]
            self.assertEqual(interval["valid"], 1000)
            np.testing.assert_allclose(
                [interval["low"], interval["high"]], np.quantile(v[1:], [0.025, 0.975])
            )

    def test_absent_classes_and_underpowered_groups(self):
        for n, p in [(29, 51), (30, 49), (50, 100), (0, 0)]:
            y = np.arange(2 * n) < p
            result = evidence.evaluate(
                np.repeat(np.arange(n), 2), y, {"gap": y}, seed=77
            )
            self.assertIsNone(result["point"]["gap_auroc"])
            self.assertEqual(result["ci95"]["gap_auroc"]["valid"], 0)
        y = np.arange(60) < 50
        result = evidence.evaluate(np.repeat(np.arange(30), 2), y, {"gap": y}, seed=77)
        self.assertEqual(result["point"]["gap_auroc"], 1.0)

    def test_no_numeric_coercion_for_bad_input(self):
        with self.assertRaises(ValueError):
            evidence.evaluate([1], [0], {"gap": [np.nan]}, seed=77)
        with self.assertRaises(ValueError):
            evidence.evaluate([1], [2], {"gap": [1]}, seed=77)
