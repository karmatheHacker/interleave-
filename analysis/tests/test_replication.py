"""Offline registration checks. All log and metadata fixtures are constructed."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

import numpy as np

from source import CANARY
import sampling
import replicate
from evidence_report import replication
from frozen import A, B
from metrics import Fit, estimates
from tests.test_robustness import fixture


def transcript(folder, sid):
    lines = [{"type": "metadata", "canary": CANARY}]
    for i, (kind, content) in enumerate(
        (
            ("user", "Fix the counter"),
            ("assistant", [{"type": "tool_use", "input": {"n": 2}}]),
            ("user", [{"type": "tool_result", "content": "private"}]),
            ("assistant", [{"type": "text", "text": "private"}]),
            ("user", "ok"),
            ("assistant", [{"type": "tool_use", "input": {}}]),
            ("assistant", [{"type": "tool_use", "input": {}}]),
        )
    ):
        lines.append(
            dict(
                type=kind,
                sessionId=sid,
                version="2.1.10",
                timestamp=f"2026-03-01T00:00:0{i}Z",
                message=dict(content=content, model="claude-opus"),
            )
        )
    path = Path(folder) / (sid + ".jsonl")
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf8")
    return path


class ReplicationTests(unittest.TestCase):
    def test_primary_shards_are_validated(self):
        for path in ("transcripts/mock.jsonl", "transcripts1/mock.jsonl", None):
            r = dict(session_id="mock", transcript_path=path)
            self.assertEqual(sampling.primary_path(r), path)
        for path in (
            "transcripts/wrong.jsonl",
            "transcripts_compact/mock.jsonl",
            "../mock.jsonl",
        ):
            with self.assertRaises(ValueError):
                sampling.primary_path(dict(session_id="mock", transcript_path=path))

    def test_suppress_partial_intervals_without_hiding_counts(self):
        table = dict(
            point={"p": 0.5, "q": 0.2},
            ci95={
                "p": dict(low=0, high=1, valid=999),
                "q": dict(low=0, high=1, valid=1000),
            },
        )
        replicate.certify({"nested": [table]})
        self.assertIsNone(table["point"]["p"])
        self.assertEqual(table["ci95"]["p"], dict(low=None, high=None, valid=999))
        self.assertEqual(table["point"]["q"], 0.2)

    def test_parallel_order_ignores_completion_time_and_untimed_records(self):
        meta = [
            dict(
                session_id=f"q{i}",
                repo_id=i,
                user_id=0 if i < 8 else i,
                agent="Claude Code",
            )
            for i in range(18)
        ]
        meta.append(dict(session_id="foreign", repo_id=0, user_id=1, agent="Codex"))
        ordered = sampling.candidates(meta, set(), Counter())
        with TemporaryDirectory() as folder:

            def fetch(sid):
                if sid == ordered[0]["session_id"]:
                    return None
                path = transcript(folder, sid)
                if sid == ordered[1]["session_id"]:
                    path.write_text(
                        json.dumps(dict(type="assistant", canary=CANARY)) + "\n",
                        encoding="utf8",
                    )
                return path

            receipts = []
            for workers in (1, 4):
                _, _, r = sampling.enroll(
                    meta, set(), fetch, target=11, workers=workers
                )
                self.assertEqual(r["exclusions"]["no_primary_transcript"], 1)
                self.assertEqual(
                    r["exclusions"]["untimed_assistant_without_timed_calls"], 1
                )
                self.assertEqual(r["exclusions"]["other_harness"], 1)
                self.assertLessEqual(r["maximum_per_contributor"], 5)
                receipts.append(r)
            self.assertEqual(receipts[0], receipts[1])

    def test_real_parser_alignment_and_privacy(self):
        with TemporaryDirectory() as root:
            rows, group, stats = sampling.derive(
                transcript(root, "mock"), "mock", 0, "fixture"
            )
        self.assertEqual([r["call"] for r in rows], [2, 3])
        self.assertEqual(rows[0]["prev_assistant_s"], 2)
        self.assertEqual(rows[0]["gap"], 3)
        self.assertEqual(rows[0]["y"], 1)
        self.assertEqual(rows[0]["reply"], 2)
        self.assertGreater(rows[0]["prior_chars"], 2)
        self.assertEqual(rows[1]["prior_chars"], 2)
        self.assertEqual(group["task"], "fix")
        self.assertNotIn("private", json.dumps((rows, group, stats)))

    def test_caps_exclusions_and_order_invariance(self):
        def entry(sid, r, u):
            return dict(session_id=sid, repo_id=r, user_id=u, agent_type="Claude Code")

        meta = [
            entry("s" + str(i), "secret" + str(i % 3), "author" + str(i % 5))
            for i in range(42)
        ]
        meta += [entry("da6566ff-old", "x", "y"), entry("old", "x", "y"), meta[0]]

        def draw(meta):
            with TemporaryDirectory() as d:
                data, groups, audit = sampling.enroll(
                    meta, {"old"}, lambda s: transcript(d, s), 15
                )
                self.assertNotIn("secret", json.dumps([groups, audit]))
                self.assertEqual(audit["exclusions"]["prior_exposure"], 2)
                self.assertEqual(audit["exclusions"]["duplicate"], 1)
                for key in ("repo", "contributor"):
                    self.assertLessEqual(
                        max(Counter(g[key] for g in groups).values()), 5
                    )
                self.assertEqual(len(np.unique(data["sid"])), 15)
                return audit

        reversed_list = list(reversed(meta))
        self.assertEqual(draw(meta), draw(reversed_list))

        def broken(s):
            raise PermissionError

        with self.assertRaises(PermissionError):
            sampling.enroll(reversed_list, {"old"}, broken, 1)

    def test_partial_or_duplicate_evaluations_stop(self):
        with TemporaryDirectory() as root:
            receipt = Path(root) / "receipt.json"
            payload = dict(fresh=None, freeze="synthetic")
            replicate.begin(receipt, payload, "fixture")
            self.assertEqual(json.loads(receipt.read_text())["canary"], CANARY)
            with self.assertRaises(SystemExit):
                replicate.begin(receipt, payload, "fixture")
            with self.assertRaises(SystemExit):
                replicate.begin(receipt.with_name("two.json"), {"fresh": {}}, "fixture")

    def test_h1_h2_h3_point_estimates_match_legacy_equations(self):
        data, _ = fixture()
        matrix = np.column_stack([data[k] for k in ("gap", "y", "size", "reply")])
        expected = estimates(matrix, Fit(A, B, 0, 0), np.random.default_rng(8))
        got = replicate.all_checks(data, 8)
        for key, v in got["point"].items():
            if "sample" not in key:
                self.assertAlmostEqual(v, expected[key], msg=key)
            self.assertEqual(got["ci95"][key]["valid"], 1000)
        tiny = replicate.all_checks(fixture(1)[0], 8)
        self.assertTrue(all(v is None for v in tiny["hypotheses"].values()))

    def test_strata_group_exclusion_and_rendering(self):
        data, _ = fixture(60)
        data.update(y2=data["y"], reply2=data["reply"])
        groups = [
            dict(scenario="A", model="opus" if i < 30 else "sonnet", repo=str(i))
            for i in range(60)
        ]
        result = replicate.analyze(data, groups, data, groups, 11)
        self.assertEqual(result["logo"]["model/opus"]["excluded_dev_sessions"], 30)
        self.assertEqual(result["logo"]["scenario/A"]["status"], "no remaining dev fit")
        self.assertEqual(result["logo"]["scenario/A"]["S2"]["status"], "ok")
        self.assertEqual(result["logo"]["repo/5"]["status"], "insufficient support")
        result["provenance"] = dict(eligible=60, projects=60, contributors=60)
        json.dumps(result, allow_nan=False)
        report = replication(dict(fresh=result, robustness={"cells": []}))
        self.assertTrue(any("reply_floor_ratio" in s for s in report))
        self.assertTrue(any("model/opus" in s for s in report))
        self.assertFalse(any("repo/" in s for s in report))
