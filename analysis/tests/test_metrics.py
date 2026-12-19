"""Hand-checkable synthetic examples for the preregistered timing statistics."""

import unittest
from unittest.mock import Mock, patch

import numpy as np

import metrics
from traces import Row


class MetricTests(unittest.TestCase):
    def test_cross_class_tie_and_highest_inclusive_recall_threshold(self):
        scores = np.array([9, 8, 7, 6, 6, 5, 4, 3, 2, 1])
        labels = np.array([1, 0, 1, 1, 0, 0, 1, 0, 1, 0])
        for order in (slice(None), slice(None, None, -1)):
            result = metrics.rank_stats(scores[order], labels[order])
            # The five positives outrank 5, 4, 3.5, 2 and 1 negatives.
            self.assertAlmostEqual(result["auroc"], 15.5 / 25)
            for target, cutoff, hits, misses in [
                (60, 6, 3, 2),
                (80, 4, 4, 3),
                (90, 2, 5, 4),
            ]:
                self.assertEqual(result[f"threshold_{target}"], cutoff)
                self.assertEqual(result[f"tp_{target}"], hits)
                self.assertEqual(result[f"fp_{target}"], misses)
                self.assertEqual(result[f"precision_{target}"], hits / (hits + misses))
                self.assertEqual(result[f"recall_{target}"], hits / 5)

    def test_trim_is_by_negative_gap_including_values_equal_to_cutoff(self):
        data = np.array(
            [[2 + 3 * x, 0, x, np.nan] for x in range(1, 101)]
            + [[900, 0, 1, np.nan], [1, 1, 500, 1]]
        )
        model = metrics.fit(data)
        self.assertEqual(model, metrics.Fit(a=2, b=3, cutoff=302, kept=100))
        # The removed outlier must still be present for scoring.
        self.assertEqual(metrics.discrimination(data, model)["gap_fp_90"], 101)
        # With four negatives the linear cutoff lies between the two largest.
        small = np.array([[5, 0, 1, 0], [8, 0, 2, 0], [11, 0, 3, 0], [111, 0, 1, 0]])
        self.assertAlmostEqual(metrics.fit(small).cutoff, 108)
        self.assertIsNone(metrics.fit(small[[0, 3]]))

    def test_padding_uses_max_and_empirical_sampling_with_replacement(self):
        rng = Mock()
        rng.choice.return_value = np.array([22, 2, 22])
        latency = np.array([2, 22])
        result = metrics.padding(np.array([1, 12, 40]), latency, rng)
        rng.choice.assert_called_once_with(latency, size=3, replace=True)
        self.assertEqual(
            result,
            dict(
                q05_s=3,
                floor_s=55,
                floor_ratio=55 / 53,
                sample_s=74,
                sample_ratio=74 / 53,
            ),
        )
        zero = metrics.padding(np.zeros(3), latency, rng)
        self.assertEqual(zero["floor_s"], 9)
        self.assertIsNone(zero["floor_ratio"])
        self.assertIsNone(zero["sample_ratio"])

    def test_strict_speed_limits_and_separate_delivery_latency(self):
        data = np.array(
            [[gap, y, 1, 1 if y else np.nan] for y in (0, 1) for gap in (5, 10, 15, 20)]
        )
        result = metrics.estimates(data, None, np.random.default_rng(0))
        for y in (0, 1):
            for index, limit in enumerate((5, 10, 15, 20)):
                self.assertEqual(result[f"label{y}_under_{limit}"], index / 4)
        self.assertEqual(result["original_s"], 50)
        self.assertEqual(result["reply_floor_s"], 50)
        self.assertEqual(result["full_gap_floor_s"], 50.75)
        self.assertIsNone(result["delta_precision_90"])

    def test_decision_boundaries_and_undefined_input(self):
        point = dict(
            delta_precision_90=0,
            label0_under_10=0.70,
            label1_under_10=0.05,
            reply_floor_ratio=3,
        )
        self.assertEqual(metrics.decisions(point), dict(H1=False, H2=True, H3=False))
        point.update(
            delta_precision_90=0.01, label0_under_10=0.69, reply_floor_ratio=2.99
        )
        self.assertEqual(metrics.decisions(point), dict(H1=True, H2=False, H3=True))
        point.update(label0_under_10=0.80, label1_under_10=0.06, reply_floor_ratio=None)
        self.assertEqual(metrics.decisions(point), dict(H1=True, H2=False, H3=None))

    def test_test_bootstrap_preserves_clusters_pairs_scores_and_never_refits(self):
        # Under gap minus size, A improves from 1/2 to 1 and B falls from 1 to 1/2.
        sessions = {
            "A": [
                Row("A", "test", 1, "", 6, 1, 1, 0, 4),
                Row("A", "test", 2, "", 8, 0, 6, 0, None),
            ],
            "B": [
                Row("B", "test", 1, "", 9, 1, 9, 0, 4),
                Row("B", "test", 2, "", 7, 0, 1, 0, None),
            ],
            "C": [],
        }
        frozen = metrics.Fit(0, 1, 10, 2)
        sampler = Mock()
        sampler.integers.return_value = np.array(
            [[0, 0, 0], [1, 1, 1], [0, 0, 1], [2, 2, 2]]
        )
        padding_rng = np.random.default_rng(1)
        with (
            patch.object(metrics, "DRAWS", 4),
            patch.object(np.random, "default_rng", side_effect=[sampler, padding_rng]),
            patch.object(metrics, "fit", side_effect=AssertionError("fit on test")),
        ):
            with self.assertRaises(ValueError):
                metrics.analyze(sessions, "test")
            summary, table, model = metrics.analyze(sessions, "test", frozen)
        sampler.integers.assert_called_once_with(3, size=(4, 3))
        self.assertIs(model, frozen)
        self.assertIsNone(summary["fit_ci95"])
        self.assertEqual(summary["counts"]["sessions"], 3)
        self.assertEqual(summary["counts"]["sessions_with_gaps"], 2)
        self.assertEqual([r["delta_precision_90"] for r in table], [0.5, -0.5, None])
        # Paired deltas are +1/2, -1/2, 0 and undefined for the empty session.
        delta = summary["ci95"]["delta_precision_90"]
        self.assertEqual(delta["valid"], 3)
        self.assertAlmostEqual(delta["low"], -0.475)
        self.assertAlmostEqual(delta["high"], 0.475)
        # Negative totals are 24, 21, 23 and 0, preserving all multiplicities.
        total = summary["ci95"]["original_s"]
        self.assertEqual(total["valid"], 4)
        self.assertAlmostEqual(total["low"], 1.575)
        self.assertAlmostEqual(total["high"], 23.925)

    def test_dev_refits_every_replicate(self):
        rows = [Row("A", "dev", x, "", 2 * x + 1, 0, x, 0, None) for x in range(1, 5)]
        with (
            patch.object(metrics, "DRAWS", 3),
            patch.object(metrics, "fit", wraps=metrics.fit) as fit,
        ):
            summary, _, model = metrics.analyze({"A": rows}, "dev")
        self.assertEqual(fit.call_count, 4)
        self.assertEqual(model.b, 2)
        self.assertEqual(summary["fit_ci95"]["b"], dict(low=2, high=2, valid=3))
        self.assertEqual(
            summary["ci95"]["gap_auroc"], dict(low=None, high=None, valid=0)
        )
