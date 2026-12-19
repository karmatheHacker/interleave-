"""Synthetic score fixtures. No transcript access or inference."""

import json
import unittest

import numpy as np

from content_stats import analyze, classify, markdown


def row(session, residual, a, c, lag="no", control=3):
    return dict(session=session, residual=residual, a=a, c=c, lag=lag, control=control)


class ContentStats(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row("x", 12, 4, 2, "yes"),
            row("x", 8, 6, 0),
            row("x", 7, 4, 3),
            row("y", 8, 4, 4),
            row("y", 2, 3, 0, "unknown", None),
        ]

    def test_all_integer_cut_points(self):
        for a in range(7):
            for c in range(7):
                if a < 4 or c == 3:
                    self.assertEqual(classify(a, c), "unclear")
                elif c < 3:
                    self.assertEqual(classify(a, c), "steering")
                else:
                    self.assertEqual(classify(a, c), "go-ahead only")
        for invalid in (-1, 7, None, 0.5, False):
            with self.assertRaises(ValueError):
                classify(6, invalid)

    def test_ratios_ties_and_missing_denominators(self):
        results = analyze(self.rows)
        groups = results["groups"]
        self.assertEqual(
            groups["all"]["point"],
            dict(
                resolved=4 / 5,
                steering=2 / 4,
                go_ahead=1 / 4,
                middle=1 / 4,
                unclear=2 / 5,
                auroc=0.75,
            ),
        )
        self.assertEqual(groups["all"]["counts"]["controls"], 4)
        self.assertEqual(groups["yes"]["point"]["steering"], 1)
        self.assertIsNone(groups["yes"]["point"]["auroc"])
        self.assertEqual(groups["no"]["point"]["auroc"], 0.5)
        self.assertEqual(groups["unknown"]["point"]["resolved"], 0)
        self.assertIsNone(groups["unknown"]["point"]["steering"])
        self.assertEqual(groups["unknown"]["ci95"]["steering"]["valid"], 0)
        self.assertEqual(results, analyze(reversed(self.rows)))
        encoded = json.dumps(results, allow_nan=False)
        self.assertEqual(markdown(json.loads(encoded)), markdown(results))
        self.assertIn("2/4 · 50.0%", markdown(results))

    def test_cluster_draws_against_explicit_repeated_rows(self):
        more = self.rows + [row("z", 10, 5, 6), row("z", 3, 5, 5)]
        boot = analyze(more)["groups"]["all"]["ci95"]
        expected_auc, expected_share = [], []
        for ids in np.random.default_rng(20261215).integers(3, size=(1000, 3)):
            drawn = [r for i in ids for r in more if r["session"] == "xyz"[i]]
            resolved = [r for r in drawn if r["a"] >= 4]
            pos = [r["residual"] for r in resolved if r["c"] <= 2]
            neg = [r["residual"] for r in resolved if r["c"] >= 4]
            expected_share.append(len(pos) / len(resolved))
            if pos and neg:
                expected_auc.append(
                    np.mean([(p > n) + 0.5 * (p == n) for p in pos for n in neg])
                )
        for name, samples in (("steering", expected_share), ("auroc", expected_auc)):
            self.assertEqual(boot[name]["valid"], len(samples))
            np.testing.assert_allclose(
                [boot[name]["low"], boot[name]["high"]],
                np.percentile(samples, [2.5, 97.5]),
            )

    def test_missing_or_invalid_inputs(self):
        empty = analyze([])
        self.assertIn("NA (0 valid)", markdown(empty))
        self.assertIsNone(empty["groups"]["all"]["point"]["resolved"])
        json.dumps(empty, allow_nan=False)
        for key, value in [
            ("session", ""),
            ("residual", float("nan")),
            ("lag", None),
            ("control", 9),
        ]:
            with self.assertRaises(ValueError):
                analyze([{**self.rows[0], key: value}])
