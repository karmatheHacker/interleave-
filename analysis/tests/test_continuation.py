from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from continuation import begin, combine
from job_results import section
import sampling
from tests.test_replication import transcript
from source import CANARY


class Continuation(unittest.TestCase):
    def test_skip_whole_prefix_and_count_only_enrolled_toward_cap(self):
        meta = [
            dict(session_id=f"s{i}", agent="Claude Code", repo_id=i, user_id=i)
            for i in range(11)
        ]
        order = sampling.candidates(meta, set(), Counter())
        for i in (0, 1, 2, 3, 4, 6):
            order[i]["user_id"] = "capped"
        for i in (5, 7):
            order[i]["user_id"] = "excluded"
        visited = []
        with TemporaryDirectory() as tmp:

            def get(sid):
                visited.append(sid)
                return transcript(tmp, sid)

            _, _, audit = sampling.enroll(meta, set(), get, 2, skip=6, prior=order[:5])
        self.assertEqual(visited, [r["session_id"] for r in order[7:9]])
        self.assertEqual(audit["cumulative_maximum_per_contributor"], 5)
        self.assertEqual(audit["checked"], 2)
        self.assertEqual(audit["exclusions"]["cap"], 1)

    def test_no_partial_estimate_or_replacement_on_failure(self):
        meta = [dict(session_id="s", repo_id=0, user_id=0, agent="Claude Code")]
        with self.assertRaisesRegex(ValueError, "Only 0"):
            sampling.enroll(meta, set(), lambda sid: None, target=2)
        with patch("sampling.derive") as derive:
            with self.assertRaises(PermissionError):
                sampling.enroll(
                    meta, set(), lambda sid: (_ for _ in ()).throw(PermissionError())
                )
            derive.assert_not_called()

    def test_unique_receipt_and_idempotent_generated_section(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            begin({"canary": CANARY}, path)
            with self.assertRaises(FileExistsError):
                begin({}, path)
            result = Path(tmp) / "results.md"
            section("a", "section 1", result)
            section("b", "section 2", result)
            orig = result.read_bytes()
            section("a", "section 1", result)
            self.assertEqual(result.read_bytes(), orig)

    def test_merge_retains_disjoint_session_clusters(self):
        d = dict(sid=np.array([0, 0, 1]), y=np.array([0, 1, 0]))
        pool = combine(d, d, 2)
        self.assertEqual(list(pool["sid"]), [0, 0, 1, 2, 2, 3])
        self.assertEqual(list(pool["y"]), [0, 1, 0] * 2)
        self.assertEqual(list(d["sid"]), [0, 0, 1])

    def test_appendix_remains_byte_identical(self):
        with TemporaryDirectory() as tmp:
            result = Path(tmp) / "results.md"
            tail = "\n## Objective and novelty comparison on dev\nRetained\n<!-- dev-section-bytes 0000000000 -->\n"
            result.write_text(CANARY + "\n" + tail, encoding="utf8", newline="\n")
            for name in ("first", "second", "first"):
                section(name, name, result)
            self.assertTrue(result.read_bytes().endswith(tail.encode()))
