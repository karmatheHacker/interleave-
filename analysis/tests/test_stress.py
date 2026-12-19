"""Tiny synthetic fixtures only. Never run the registered stress grid here."""

import unittest
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import stress


class SyntheticStress(unittest.TestCase):
    def test_design(self):
        rows = list(stress.settings(np.random.default_rng(17)))
        self.assertEqual(rows, list(stress.settings(np.random.default_rng(17))))
        self.assertEqual(len({name for _, name, _ in rows}), 62)
        self.assertEqual(sum(section == "joint" for section, _, _ in rows), 24)
        self.assertEqual(
            {(s.padding, s.resolution) for section, _, s in rows if section == "cross"},
            {(p, r) for p in stress.GRID["padding"] for r in stress.GRID["resolution"]},
        )
        for key, levels in stress.GRID.items():
            self.assertEqual(
                {getattr(s, key) for section, _, s in rows if section != "joint"},
                set(levels),
            )

    def test_budget_is_per_session_and_skips_positives(self):
        gap = np.array([[1, 1, 3, 5], [4, 7, 5, 30]])
        y = np.array([[1, 0, 0, 0], [0, 1, 0, 0]])
        expected = [[1, 21, 13, 5], [21, 7, 18, 30]]
        np.testing.assert_array_equal(stress._pad(gap, y, 21, True), expected)
        np.testing.assert_array_equal(
            stress._pad(gap, y, 21, False), [[1, 21, 21, 21], [21, 7, 21, 30]]
        )

    def test_latent_traces_paired_across_policies(self):
        for law in stress.GRID["law"]:
            base = stress.Setting(law=law, length=5, rate=0.5)

            def draw(s):
                return stress._simulate(
                    np.random.default_rng(10), s, 1, 0.02, sessions=3
                )

            plain = draw(base)
            for policy in stress.GRID["padding"]:
                padded = draw(replace(base, padding=policy, resolution=60))
                for i in (0, 2, 3, 4, 5, 6):
                    np.testing.assert_array_equal(plain[i], padded[i])
                gap, observed, _, y, *_ = padded
                self.assertTrue(np.all(observed >= gap))
                np.testing.assert_array_equal(observed[y], gap[y])
                if policy == "budgeted":
                    self.assertTrue(np.all((observed - gap).sum(axis=1) <= 30 + 1e-10))

    def test_native_order_and_sparse_effects(self):
        # Clock phase causes the first subsecond gap to cross a tick.
        gap = np.full((2, 4), 0.5)
        chars = np.full_like(gap, 20)
        y = np.array([[1, 1, 0, 0], [1, 0, 0, 1]], dtype=bool)
        phase = np.array([[0.75], [0]])
        runtime = np.ones_like(gap)
        visible = np.array([[1, 0, 1, 1], [1, 0, 1, 0]], dtype=bool)
        trace = gap, gap, chars, y, phase, runtime, visible
        log, provider, tools, effects = stress._views(trace, 1, 0.25, 0.025)
        np.testing.assert_array_equal(log[3]["gap"], [1, 0, 1, 0, 0, 1, 0, 1])
        np.testing.assert_array_equal(log[3]["residual"], log[3]["gap"] - 0.75)
        np.testing.assert_array_equal(tools[3]["gap"], log[3]["gap"])
        np.testing.assert_array_equal(provider[3]["gap"], [1, 2, 1, 2, 1, 2])
        np.testing.assert_array_equal(provider[2], [1, 0, 0, 0, 0, 1])
        np.testing.assert_array_equal(effects[1], [0, 0, 1])
        np.testing.assert_array_equal(effects[2], [True, False, False])
        np.testing.assert_array_equal(effects[3]["gap"], [3, 1, 3])
        visible.fill(False)
        self.assertEqual(list(stress._views(trace, 1, 0, 0))[-1][1].size, 0)

    def test_strict_boundaries_and_unsupported_groups(self):
        def flag(area, precision):
            return stress._failure(
                dict(gap_auroc=area, gap_precision_90=precision), "gap"
            )

        self.assertEqual(flag(0.8, 0.5), "neither")
        self.assertEqual(flag(0.79, 0.5), "AUROC")
        self.assertEqual(flag(0.8, 0.49), "P90")
        self.assertEqual(flag(0.79, 0.49), "both")
        self.assertEqual(flag(None, None), "NA")
        cells = [
            dict(sensor="S1", scenario=name, point=dict(residual_auroc=area))
            for name, area in (("empty", None), ("high", 0.95), ("low", 0.42))
        ]
        self.assertEqual(stress._worst(cells, "S1", "auroc"), "low")
        self.assertIsNone(stress._worst(cells, "S4", "auroc"))

    def test_plot_includes_canary(self):
        from source import CANARY

        cells = [
            dict(
                scenario="fixture",
                sensor=s,
                section="sweep",
                failure="NA",
                **asdict(stress.Setting()),
            )
            for s in stress.SENSORS
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.png"
            stress.plot(cells, path)
            self.assertIn(CANARY.encode(), path.read_bytes())

    def test_session_bootstrap_on_handmade_fixture(self):
        labels = np.tile([False, True, False, True], (32, 1))
        gap = np.where(labels, 11.0, 1.0)
        ones = np.ones_like(gap)
        trace = (gap, gap, ones, labels, np.zeros((32, 1)), ones, labels & False)
        rows = [("sweep", "fixture", stress.Setting(length=4))]
        with (
            patch.object(stress, "settings", return_value=rows),
            patch.object(stress, "_simulate", return_value=trace),
            patch.object(stress, "plot"),
        ):
            result = stress.run(1, 0, 0)
        log, provider, tools, effects = result["cells"]
        for cell in (log, provider, tools):
            self.assertEqual(cell["sessions"], 32)
            self.assertEqual(cell["positives"], 64)
            self.assertEqual(cell["failure"], "neither")
            for interval in cell["ci95"].values():
                self.assertGreaterEqual(interval["valid"], 1000)
        self.assertEqual(log["point"]["cost"], 1)
        self.assertEqual(effects["sessions"], 0)
        self.assertTrue(all(v is None for v in effects["point"].values()))
        self.assertEqual(effects["failure"], "NA")
        self.assertIsNone(result["worst"]["S4"]["auroc"])
