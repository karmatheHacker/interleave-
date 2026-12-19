"""Aggregate display rules. No log reads, PDF dependencies or experiment runs."""

import unittest

import paper


def group(**overrides):
    # Boundary values for unit tests only. No generated files are changed.
    points = dict(
        delta_precision_90=0,
        label0_under_10=0.70,
        label1_under_10=0.05,
        reply_floor_ratio=3,
        residual_auroc=0.8,
        residual_precision_90=0.5,
    )
    intervals = {k: dict(low=v, high=v, valid=1000) for k, v in points.items()}
    return dict(
        dict(
            status="ok",
            sessions=30,
            positives=50,
            gaps=51,
            point=points,
            ci95=intervals,
            score="residual",
            failure="neither",
        ),
        **overrides,
    )


class PaperTests(unittest.TestCase):
    def test_underpowered_groups_cannot_leak_point_estimates(self):
        for case in (
            group(sessions=29),
            group(positives=49),
            group(gaps=50),
            group(status="insufficient support"),
            None,
        ):
            self.assertEqual(paper.metric(case, "residual_auroc"), "NA")
            self.assertEqual(paper.failure(case), "NA")
            self.assertEqual(paper.judgment(case), ("NA", "NA", "NA"))

    def test_no_point_without_a_valid_interval(self):
        for changes in (
            dict(valid=999),
            dict(low=None),
            dict(high=float("inf")),
            dict(high=0.5, low=0.9),
        ):
            case = group()
            case["ci95"]["residual_auroc"].update(changes)
            self.assertIsNone(paper.estimate(case, "residual_auroc"))

    def test_directional_checks_use_unrounded_values(self):
        case = group()
        self.assertEqual(paper.judgment(case), ("Missed", "Met", "Missed"))
        case["point"].update(
            delta_precision_90=0.00001,
            label1_under_10=0.05001,
            reply_floor_ratio=2.99999,
        )
        self.assertEqual(paper.judgment(case), ("Met", "Missed", "Met"))

    def test_failure_grid_is_checked_against_estimates(self):
        case = group()
        self.assertEqual(paper.failure(case), "neither")
        case["point"]["residual_precision_90"] = 0.49999
        with self.assertRaisesRegex(ValueError, "classification"):
            paper.failure(case)
        case["failure"] = "P90"
        self.assertEqual(paper.failure(case), "P90")

    def test_build_rejects_unlabeled_evidence_before_rendering(self):
        with self.assertRaisesRegex(ValueError, "canary"):
            paper.build({"canary": ""})
        with self.assertRaisesRegex(ValueError, "synthetic"):
            paper.build({"canary": paper.CANARY, "stress": {"synthetic": False}})
        with self.assertRaisesRegex(ValueError, "seed"):
            paper.build(
                {
                    "canary": paper.CANARY,
                    "stress": {"synthetic": True, "seed": 1},
                    "freeze": "00000002",
                }
            )

    def test_abstract_distinguishes_available_evidence(self):
        cells = [
            group(section="cross", sensor="S1", resolution=0.001, padding=policy)
            for policy in ("none", "sampled")
        ]
        stress = dict(cells=cells, worst={"S1": dict(precision_90=None, auroc=None)})
        for fresh in (None, {"primary": group()}, {"primary": group(sessions=29)}):
            text = paper.abstract(dict(fresh=fresh, stress=stress))
            self.assertTrue(150 <= len(text.split()) <= 250)
            self.assertEqual(
                "held-out SWE-chat" in text,
                paper.supported((fresh or {}).get("primary")),
            )

    def test_unavailable_metric_or_hourly_support(self):
        case = group()
        self.assertIsNone(paper.estimate(case, "unavailable"))
        case["point"]["rho_hour"] = 0.8
        case["ci95"]["rho_hour"] = case["ci95"]["residual_auroc"]
        for hours in (None, group(sessions=29), group(positives=49)):
            case["hour_support"] = hours
            self.assertIsNone(paper.estimate(case, "rho_hour"))
        case["hour_support"] = group()
        self.assertEqual(paper.estimate(case, "rho_hour"), (0.8, 0.8, 0.8))
        case["ci95"].pop("rho_hour")
        self.assertIsNone(paper.estimate(case, "rho_hour"))

    def test_unsupported_replication_is_not_described_as_pending(self):
        cells = [
            group(section="cross", sensor="S1", resolution=0.001, padding=policy)
            for policy in ("none", "sampled")
        ]
        stress = dict(cells=cells, worst={"S1": dict(precision_90=None, auroc=None)})
        text = paper.abstract(
            dict(fresh={"primary": group(positives=49)}, stress=stress)
        )
        self.assertIn("evaluated", text)
        self.assertNotIn("remains open", text)

    def test_fresh_labels_must_match_coverage(self):
        with self.assertRaisesRegex(ValueError, "sessions and gaps"):
            paper.field_results(None, dict(primary=group(), refined=group(gaps=52)))

    def test_worst_perturbation_respects_valid_draws_sensor_and_baseline(self):
        def cell(family, p90, sensor="S1"):
            row = group(family=family, sensor=sensor)
            row["point"]["residual_precision_90"] = p90
            return row

        baseline = cell("baseline", 0.4)
        padding = cell("padding", 0.5)
        excluded = cell("padding", 0.2)
        excluded["ci95"]["residual_precision_90"]["valid"] = 999
        sensor = cell("sensors", 0.55)
        cells = [
            excluded,
            padding,
            cell("budget", 0.6),
            cell("sensors", 0.1, "S2"),
            baseline,
            sensor,
        ]
        self.assertIs(paper.worst_perturbation(cells, "resolution"), sensor)
        self.assertIs(paper.worst_perturbation(cells, "padding"), padding)
        self.assertIs(paper.worst_perturbation(cells, "budget"), baseline)
        self.assertIsNone(paper.worst_perturbation(cells, "compaction"))
