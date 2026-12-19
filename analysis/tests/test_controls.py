import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import controls
import lane
import coverage_audit
from source import CANARY


class RoutingTests(unittest.TestCase):
    def fixtures(self):
        with TemporaryDirectory() as folder:
            return list(lane.simulate(8, Path(folder) / "fixture", count=1))

    def test_matched_synthetic_fixture(self):
        cases = self.fixtures()
        self.assertEqual(lane.CANARY, CANARY)
        self.assertEqual(len(controls.verify(cases, 1)), 1)
        self.assertTrue(
            controls.encoded(cases).startswith(("# " + CANARY + "\n").encode())
        )
        self.assertEqual(controls.encoded(cases), controls.encoded(self.fixtures()))
        self.assertEqual([x["changed_without_override"] for x in cases], [0, 1, 0, 1])

    def test_mutations_rejected(self):
        sample = self.fixtures()
        for k, v in [
            ("actor_type", 6),
            ("confidence", 0),
            ("earliest_visible_at", "2020-12-01T00:00:00Z"),
            ("gap_ms", "[]"),
            ("extra", "oops"),
            ("padded_ms", 1),
        ]:
            rows = deepcopy(sample)
            rows[0][k] = v
            with self.assertRaises(ValueError):
                controls.verify(rows, 1)

    def test_worker_failure_is_fatal(self):
        with patch("controls.subprocess.check_output", side_effect=OSError):
            with self.assertRaises(OSError):
                controls.run(1)

    def test_missing_counterfactual_change_is_fatal(self):
        with patch("lane.choose", return_value="regular"):
            with self.assertRaises(ValueError):
                self.fixtures()

    def test_cross_harness_anchor(self):
        def call(t):
            return dict(
                info=dict(role="assistant"),
                parts=[
                    dict(
                        type="tool", state=dict(input={}, time=dict(start=t, end=t + 5))
                    )
                ],
            )

        def msg(t):
            return dict(
                info=dict(role="user", time=dict(created=t)),
                parts=[dict(type="text", text="ok")],
            )

        r = coverage_audit.opencode([call(1), msg(4), call(12), msg(21), call(30)], 1)
        self.assertEqual((r["gaps"], r["positives"]), (2, 1))
        self.assertIsNone(r["point"]["residual_auroc"])
