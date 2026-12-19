"""Constructed timing data only. No source inventory or model requests."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import robustness as rob


def fixture(n=60):
    def repeat(*row):
        return np.tile(row, n)

    sid = np.repeat(np.arange(n), 5)
    gap = repeat(1.0, 12.0, 2.0, 18.0, 1.0)
    data = dict(
        sid=sid,
        y=repeat(0, 1, 0, 1, 0),
        gap=gap,
        size=repeat(1, 3, 2, 3, 2),
        prior_chars=repeat(0, 1, 2, 3, 4),
        end=1_740_000_000 + 60 * sid + repeat(1.8, 13.8, 15.8, 33.8, 34.8),
        prev_assistant_s=repeat(np.nan, 12, 2, 18, 1),
        reply=repeat(np.nan, 3, np.nan, 15, np.nan) + (sid >= n // 2),
        post_compaction=repeat(False, False, False, True, True),
    )
    # One positive target. The negative is deliberately much larger.
    dev = dict(
        y=np.array([0, 1]),
        gap=np.array([999.0, 10.0]),
        size=np.array([1, 2]),
        prior_chars=np.array([0, 4]),
    )
    return data, dev


class Perturbations(unittest.TestCase):
    def test_dev_targets_and_negative_only_padding(self):
        data, dev = fixture(1)
        extra = rob._padding(data, dev, 0, 1, np.random.default_rng(5))
        np.testing.assert_equal(extra["sampled"], [9, 0, 8, 0, 9])
        # Target matches the dev positive residual of 8 seconds.
        np.testing.assert_equal(extra["length_aware"], [8, 0, 8, 0, 9])
        # Two excess seconds per character, added to the writing predictor.
        np.testing.assert_equal(extra["reading"], [0, 0, 4, 0, 9])
        for delay in extra.values():
            np.testing.assert_equal(delay[data["y"] == 1], [0, 0])
            self.assertTrue((delay >= 0).all())
        self.assertTrue((extra["uniform"] <= 10).all())
        dev["prior_chars"][:] = 0
        self.assertIsNone(
            rob._padding(data, dev, 0, 1, np.random.default_rng(5))["reading"]
        )

    def test_budget_carries_forward_and_resets_between_sessions(self):
        sid = np.array([2, 2, 2, 5, 5])
        extra = np.array([2, 3, 5, 3, 1])
        np.testing.assert_equal(rob._preceding(sid, extra), [0, 2, 5, 0, 3])
        np.testing.assert_equal(rob._budget(sid, extra, 4), [2, 2, 0, 3, 1])

    def test_floor_endpoints_share_noise_and_clamp_reversals(self):
        start = np.array([900_000, 1_100_000, 900_000])
        end = np.array([1_100_000, 1_000_000, 1_100_000])
        np.testing.assert_equal(rob._interval(start, end, 1_000_000), [1, 0, 1])
        left, right = rob._endpoint_draws(
            np.array([0, 0, 1]), start, end, np.random.default_rng(7)
        )
        self.assertEqual(right[0], left[1])
        self.assertNotEqual(right[0], right[2])

    def test_unobserved_reply_or_missing_dev_target_is_not_imputed(self):
        data, dev = fixture(3)
        data["reply"][:5] = np.nan
        self.assertFalse(any(mask[:5].any() for mask in rob._fast(data)))
        dev["y"][:] = 0
        result = rob.run(data, dev, 0, 1, 4)
        for cell in result["cells"]:
            if cell["family"] in {"padding", "budget"}:
                self.assertTrue(cell["unavailable"])
                self.assertIsNone(cell["point"]["cost"])
        self.assertIsNone(result["extrema"]["pair"]["gap_auroc"]["worst"])


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = rob.run(*fixture(), 0, 1, 42)
        cls.cells = {c["scenario"]: c for c in cls.result["cells"]}

    def test_control_cost_and_intervals_use_complete_clusters(self):
        cell = self.cells["budget/1s"]
        self.assertEqual(
            (cell["sessions"], cell["positives"], cell["gaps"]), (60, 120, 300)
        )
        self.assertEqual(cell["point"]["cost"], 5 / 4)
        self.assertEqual(cell["ci95"]["cost"], dict(low=1.25, high=1.25, valid=1000))
        self.assertEqual(self.cells["padding/sampled"]["point"]["cost"], 30 / 4)
        self.assertEqual(self.cells["baseline"]["point"]["gap_auroc"], 1)
        self.assertEqual(
            len([c for c in self.cells.values() if c["family"] == "pair"]), 6
        )
        self.assertEqual(len(self.cells), len(self.result["cells"]))
        json.dumps(self.result, allow_nan=False)

    def test_proxy_sensors_and_unsupported_external_effects(self):
        self.assertEqual(self.cells["S2/1ms"]["gaps"], 240)
        for sensor in ("S1", "S2", "S3"):
            cell = self.cells[f"{sensor}/60s"]
            self.assertEqual(cell["point"]["gap_auroc"], 0.5)
            self.assertEqual(cell["ci95"]["gap_precision_80"]["valid"], 1000)
            self.assertEqual("residual_auroc" in cell["point"], sensor == "S1")
        self.assertIsNone(self.cells["S4/1ms"]["point"]["gap_auroc"])
        self.assertTrue(self.cells["S4/1ms"]["unavailable"])
        groups = self.result["extrema"]
        self.assertEqual(groups["resolution"]["gap_auroc"]["first_failure"], "S1/60s")
        self.assertEqual(
            groups["sensors_1ms"]["gap_auroc"]["worst_ties"],
            ["S1/1ms", "S2/1ms", "S3/1ms"],
        )

    def test_strict_support_after_loss_or_splitting(self):
        for level in ("speed/fast", "speed/slow"):
            self.assertEqual(self.cells[level]["sessions"], 30)
        self.assertEqual(self.cells["compaction/after"]["gaps"], 120)
        counts = [self.cells[f"missing/{p}%"]["gaps"] for p in rob.MISSING]
        self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertIsNone(self.cells["missing/50%"]["point"]["gap_auroc"])

    def test_plot_carries_canary(self):
        from source import CANARY

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.png"
            rob.plot(self.result, path)
            self.assertIn(CANARY.encode(), path.read_bytes())
