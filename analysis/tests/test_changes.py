"""Hand-built fixtures for the flag-rate prototype. No transcript access."""

import math
import unittest
from unittest.mock import patch

import numpy as np

import changes

PARAMS = dict(low=0.2, high=0.8, threshold=2.0)


def stream(flags):
    # Each hit contributes log(4), each miss contributes -log(4).
    return np.array([(40 if flag else 1, 1, flag) for flag in flags])


def singleton_pairs(n, label):
    return dict(sid=np.arange(n), y=[label] * n, gap=[1] * n, size=[1] * n)


class StreamTests(unittest.TestCase):
    def test_development_smoothing_and_unordered_alternative(self):
        dev = dict(sid=[0, 0, 1, 1], gap=[1, 40, 2, 40], size=[1] * 4, y=[0, 1, 0, 1])
        self.assertEqual(
            changes.calibrate(dev), dict(low=1 / 6, high=0.5, threshold=math.log(20))
        )
        with self.assertRaises(ValueError):
            changes.calibrate(dict(dev, y=[1, 0, 1, 0]))
        with self.assertRaises(ValueError):
            changes.calibrate(dict(dev, y=[0] * 4))

    def test_silent_initialization_reflection_and_reset(self):
        detector = changes.CUSUM(PARAMS)
        sequence = stream([0, 0, 1, 0, 1, 1, 1, 0, 0])
        alerts = [detector.update(gap, size) for gap, size, _ in sequence]
        self.assertEqual(
            [a for a in alerts if a],
            [
                dict(direction="increase", call_index=6),
                dict(direction="decrease", call_index=9),
            ],
        )

    def test_invalid_input_does_not_advance_detector(self):
        detector = changes.CUSUM(PARAMS)
        with self.assertRaises(ValueError):
            detector.update(float("nan"), 1)
        self.assertEqual(detector.call_index, 0)
        with self.assertRaises(ValueError):
            changes.CUSUM(dict(PARAMS, high=PARAMS["low"]))

    def test_delay_includes_first_gap_and_respects_censoring(self):
        before = stream([1, 1, 1])
        after = stream([0, 0, 0])
        self.assertEqual(
            changes._delay(before, after, "decrease", PARAMS), (2, 2, True)
        )
        self.assertEqual(
            changes._delay(after, before, "increase", PARAMS), (2, 80, True)
        )
        self.assertEqual(
            changes._delay(before, after[:1], "decrease", PARAMS), (1, 1, False)
        )
        self.assertEqual(
            changes._delay(before, after, "increase", PARAMS), (3, 3, False)
        )


class BenchmarkTests(unittest.TestCase):
    def test_kaplan_meier_ties_and_unreached_quantiles(self):
        times = np.array([1, 2, 2, 4])
        observed = np.array([False, True, False, True])
        w = np.array([[1, 1, 1, 1], [0, 2, 2, 0], [4, 0, 0, 0]])
        median, p90 = changes._quantiles(times, observed, w)
        np.testing.assert_equal(median, [4, 2, np.nan])
        np.testing.assert_equal(p90, [4, np.nan, np.nan])

    def test_support_and_undefined_delays_for_single_call_segments(self):
        for n in (49, 50):
            table = changes.benchmark(
                singleton_pairs(n, 1), singleton_pairs(n, 0), PARAMS, 7
            )
            self.assertEqual(len(table["curve"]), 3)
            (row,) = [r for r in table["curve"] if r["primary"]]
            controls = row["unspliced"]
            self.assertEqual(
                (controls["sessions"], controls["positives"], controls["gaps"]),
                (n, n, n * 2),
            )
            alarms = controls["point"]["false_alarms_per_1000"]
            self.assertEqual(alarms, 0 if n == 50 else None)
            for key in ("supervised_to_autonomous", "autonomous_to_supervised"):
                delays = row[key]
                self.assertEqual(delays["point"]["censored"], 1 if n == 50 else None)
                self.assertEqual(
                    delays["ci95"]["censored"]["valid"], 1000 if n == 50 else 0
                )
                self.assertIsNone(delays["point"]["median_seconds"])
                self.assertEqual(delays["ci95"]["p90_calls"]["valid"], 0)

    def test_intact_alarm_denominator_uses_all_calls_and_pair_weights(self):
        pairs = [(stream([0, 0, 1, 1]), stream([0, 0]))] * 50
        table = changes._controls(pairs, PARAMS, changes.weights(50, 9))
        self.assertAlmostEqual(table["point"]["false_alarms_per_1000"], 1000 / 6)
        self.assertEqual(table["ci95"]["false_alarms_per_1000"]["valid"], 1000)

    def test_cuts_reused_across_thresholds_and_seeded(self):
        a = dict(sid=[2, 1, 2, 1], y=[0, 1, 0, 1], gap=[30, 10, 40, 20], size=[1] * 4)
        b = dict(a, gap=[3, 1, 4, 2], y=[0] * 4)
        with patch.object(changes, "_delays", return_value={}) as capture:
            changes.benchmark(a, b, PARAMS, 42)
        cut_seed = np.random.SeedSequence(42).spawn(2)[0]
        rng = np.random.default_rng(cut_seed)
        lengths = [rng.integers(1, [3, 3]) for _ in range(2)]
        for call in capture.call_args_list:
            pairs, direction, _, _ = call.args
            for k, (x, y) in enumerate(pairs):
                i, j = lengths[k]
                source = np.array([1 + k * 2, 2 + k * 2])
                if direction == "decrease":
                    np.testing.assert_equal(x[:, 0], 10 * source[:i])
                    np.testing.assert_equal(y[:, 0], source[-j:])
                else:
                    np.testing.assert_equal(x[:, 0], source[:j])
                    np.testing.assert_equal(y[:, 0], 10 * source[-i:])
        with self.assertRaises(ValueError):
            changes.benchmark(a, dict(b, sid=[1] * 4), PARAMS, 42)
