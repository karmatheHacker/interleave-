"""Synthetic checks for the dev-fitted replay comparison."""

import json
import unittest
from unittest.mock import Mock, patch

import numpy as np

import replay_metrics as replay


def row(sid, y, residual, surprise):
    return dict(session_id=sid, y=y, residual=residual, surprise=surprise)


DEV = [row("D", 1, 5, 2), row("D", 0, 5, 0)]


class ReplayMetricTests(unittest.TestCase):
    def test_unpenalized_intercept_and_unit_ridge_on_standardized_slopes(self):
        dev = [
            row("D", 1, 10, 0),
            row("D", 1, 0, 1),
            row("D", 0, 0, 0),
            row("E", 0, 5, 0),
            row("E", 0, -5, -1),
        ]
        model = replay.fit_logistic(dev)
        x = np.array([[10, 0], [0, 1], [0, 0], [5, 0], [-5, -1]])
        np.testing.assert_allclose(model["mean"], x.mean(axis=0))
        np.testing.assert_allclose(model["scale"], x.std(axis=0))
        z = (x - x.mean(axis=0)) / x.std(axis=0)
        # Reusing JSON parameters should require no access to y.
        unlabeled = [dict(residual=a, surprise=b) for a, b in x]
        p = replay.predict(json.loads(json.dumps(model)), unlabeled)
        err = p - [1, 1, 0, 0, 0]
        self.assertAlmostEqual(err.sum(), 0, places=6)
        np.testing.assert_allclose(z.T @ err, -np.array(model["slopes"]), atol=1e-6)

    def test_separable_and_constant_features(self):
        model = replay.fit_logistic(DEV)
        self.assertEqual(model["slopes"][0], 0.0)
        p = replay.predict(model, DEV)
        self.assertGreater(p[0], 0.5)
        self.assertLess(p[0], 1)
        self.assertAlmostEqual(p.sum(), 1)
        repeated = [row("D", y, 0, 0) for y in (0, 0, 0, 1)]
        np.testing.assert_allclose(
            replay.predict(replay.fit_logistic(repeated), repeated), 0.25
        )

    def test_frozen_test_and_paired_cluster_bootstrap(self):
        # The dev model uses surprise alone, giving an improvement on A and
        # a loss on B. Empty cluster C is drawn with the same probability.
        rows = [
            row("A", 1, 0, 2),
            row("A", 0, 2, 0),
            row("B", 1, 2, 0),
            row("B", 0, 0, 2),
        ]
        sampler = Mock()
        sampler.integers.return_value = np.array(
            [[0, 0, 0], [1, 1, 1], [0, 1, 2], [2, 2, 2]]
        )
        with (
            patch.object(np.random, "default_rng", return_value=sampler),
            patch.object(replay, "_fit", wraps=replay._fit) as fit,
        ):
            result = replay.evaluate(
                DEV, rows, test=True, sessions=["A", "B", "C"], draws=4
            )
        self.assertEqual(fit.call_count, 1)
        self.assertEqual(result["logistic"], replay.fit_logistic(DEV))
        self.assertEqual(result["counts"]["sessions"], 3)
        self.assertEqual(result["counts"]["sessions_with_rows"], 2)
        sampler.integers.assert_called_once_with(3, size=(4, 3))
        self.assertEqual(result["point"]["delta_precision_90"], 0)
        for name in ("residual", "surprise", "combined"):
            self.assertEqual(result["point"][f"{name}_auroc"], 0.5)
            for target in (90, 80, 60):
                self.assertEqual(result["point"][f"{name}_precision_{target}"], 0.5)
        ci = result["ci95"]["delta_precision_90"]
        self.assertEqual(ci["valid"], 3)
        self.assertAlmostEqual(ci["low"], -0.475)
        self.assertAlmostEqual(ci["high"], 0.475)
        json.dumps(result, allow_nan=False)

    def test_dev_refits_and_is_repeatable(self):
        rows = DEV + [row("E", 0, 1, 3), row("E", 1, 3, 0)]
        with patch.object(replay, "_fit", wraps=replay._fit) as fit:
            result = replay.evaluate(rows, rows, draws=12)
        self.assertEqual(fit.call_count, 13)
        self.assertEqual(result, replay.evaluate(rows, rows, draws=12))

    def test_undefined_estimates_and_invalid_inputs(self):
        for rows in ([], DEV[:1]):
            result = replay.evaluate(rows, rows, draws=2)
            self.assertIsNone(result["logistic"])
            self.assertIsNone(result["point"]["surprise_auroc"])
            self.assertEqual(result["ci95"]["delta_precision_90"]["valid"], 0)
            json.dumps(result, allow_nan=False)
        for ids in (["D", "D"], ["E"]):
            with self.assertRaises(ValueError):
                replay.evaluate(DEV, DEV, sessions=ids)
        for bad in (row("E", 2, 1, 1), row("E", 0, np.nan, 1)):
            with self.assertRaises(ValueError):
                replay.fit_logistic(DEV + [bad])
