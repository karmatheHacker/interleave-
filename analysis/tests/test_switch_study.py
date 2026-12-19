"""Handmade timing fixtures only. Never generate registered sessions here."""

import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import changes
from frozen import CUTOFF
from source import CANARY
import switch_study as study


def dev_fixture():
    return dict(
        counts=dict(gaps=10, label0=6, label1=4),
        point=dict(residual_threshold_90=CUTOFF, residual_fp_90=1, residual_tp_90=4),
    )


def fixed_segments(rng, spec, a, b, sessions):
    # Hand-built calls do not use the supplied random generator.
    shape = (sessions, spec.length)
    y = np.full(shape, spec.rate > 0)
    gap = np.where(y, 60.0, 1.0)
    ones = np.ones(shape)
    return gap, gap, ones, y, np.zeros((sessions, 1)), ones, np.zeros_like(y)


def fixture(pairs=32):
    with (
        patch.object(study, "PAIRS", pairs),
        patch.object(study, "LENGTH", 8),
        patch.object(study.stress, "_simulate", side_effect=fixed_segments),
    ):
        return study.run(121, dev_fixture())


class SwitchStudy(unittest.TestCase):
    def test_calibration_matches_dev_sufficient_statistics(self):
        dev = dev_fixture()
        flags = np.array(
            [True, False, False, False, False, False, True, True, True, True]
        )
        frame = dict(
            sid=np.zeros(10),
            y=[0] * 6 + [1] * 4,
            size=np.ones(10),
            gap=np.where(flags, 60, 1),
        )
        self.assertEqual(study.calibrate(dev), changes.calibrate(frame))
        for key, value in (
            ("residual_threshold_90", CUTOFF + 1),
            ("residual_tp_90", 5),
            ("residual_fp_90", 7),
            ("residual_tp_90", 0),
        ):
            bad = dev_fixture()
            bad["point"][key] = value
            with self.assertRaises(ValueError):
                study.calibrate(bad)

    def test_pair_support_and_no_switch_control(self):
        report = fixture()
        self.assertEqual(report, fixture())
        self.assertTrue(report["synthetic"])
        self.assertEqual(report["canary"], CANARY)
        self.assertEqual(report["seed"], 121)
        json.dumps(report, allow_nan=False)
        self.assertEqual(
            [i["threshold"] for i in report["curve"]], list(map(math.log, [5, 20, 100]))
        )
        self.assertEqual([i["primary"] for i in report["curve"]], [False, True, False])
        for item in report["curve"]:
            control = item["unspliced"]
            self.assertEqual(control["sessions"], 32)
            self.assertEqual(control["positives"], 32 * 8)
            self.assertEqual(control["gaps"], 32 * 8 * 2)
            self.assertEqual(control["point"][study.FALSE_ALARMS], 0.0)
            self.assertEqual(control["ci95"][study.FALSE_ALARMS]["valid"], 1000)
            for key in study.DIRECTIONS:
                g = item[key]
                self.assertEqual(g["sessions"], 32)
                self.assertLess(g["gaps"], control["gaps"])
                self.assertIsNotNone(g["point"]["censored"])
                for field, v in g["point"].items():
                    ci = g["ci95"][field]
                    if v is not None:
                        self.assertEqual(ci["valid"], 1000)
                    else:
                        self.assertIsNone(ci["high"])
                        self.assertIn(field, g["undefined"])

    def test_censoring_is_distinct_from_incomplete_interval(self):
        table = dict(
            status="ok",
            point={"median_calls": 4, "p90_calls": None},
            ci95={
                k: dict(low=2, high=8, valid=982) for k in ("median_calls", "p90_calls")
            },
        )
        study._certify(table)
        self.assertIn("incomplete interval", study._display(table, "median_calls"))
        self.assertIn("unreached", study._display(table, "p90_calls"))
        for k in table["point"]:
            self.assertEqual(table["ci95"][k], dict(low=None, high=None, valid=982))
            self.assertIsNone(table["point"][k])

    def test_report_and_plot_with_no_identifiable_median(self):
        report = fixture(2)
        text = study.markdown(report)
        self.assertIn("NA · insufficient support", text)
        self.assertIn("log(20) primary", text)
        self.assertIn("False alarms per 1,000", text)
        self.assertIn("figures/switch.png", text)
        with TemporaryDirectory() as tmp:
            for data in (report, fixture()):
                path = Path(tmp) / "fixture.png"
                study.plot(data, path)
                self.assertIn(CANARY.encode(), path.read_bytes())
