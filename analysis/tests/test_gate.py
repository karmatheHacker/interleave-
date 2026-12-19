"""Dev checkpoint invariants. All examples are synthetic."""

import json
import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from cohort import PILOT, flags, never, exclusion
from replay_sample import group_sample
from surprise import forecast_prompt, score
from views import build_views
from replay import materialize
from review import render
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch


class GateTests(unittest.TestCase):
    def test_review_preserves_masked_text_and_cannot_close_script_tag(self):
        row = SimpleNamespace(
            session_id="anonymous",
            call_index=1,
            label=1,
            label_v2=1,
            typed_ahead_v2=None,
            gap_s=1,
            input_chars=0,
        )
        proposal = {"tool": "Bash", "purpose": "</script><script>alert(0)</script>"}
        answer = dict(
            forecasts=[proposal],
            votes=[False],
            decisions=[False],
            matches=0,
            surprise=1,
        )
        with patch("replay.sanitized", return_value=r'{"input":"bad\q"}'):
            records, sample = materialize(
                [(row, "", {"tool": "Bash", "input": {}})],
                [answer],
                dict(a=1, b=0),
                dict(seed=7),
            )
        self.assertEqual(records[0]["masked_text_fallback"], 1)
        self.assertIn("bad", sample[0]["actual"]["input"])
        with TemporaryDirectory() as folder:
            page = Path(folder) / "review.html"
            render(page, sample)
            self.assertEqual(page.read_text(encoding="utf8").count("</script>"), 1)

    def test_pilot_locks(self):
        self.assertEqual(len(PILOT), 20)
        self.assertEqual(flags("07b57159-x"), dict(piloted=1, partially_read=0))
        self.assertEqual(flags("c84c0ad3-x"), dict(piloted=0, partially_read=1))
        self.assertFalse(never("c84c0ad3"))
        self.assertTrue(never("unseen"))

    def test_refined_exclusions_and_attachments(self):
        def test(text, **meta):
            return exclusion(dict(message=dict(content=text), **meta), text)

        self.assertTrue(test("<bash-stdout>ok</bash-stdout>"))
        self.assertTrue(test("<task-notification>ok</task-notification>"))
        self.assertTrue(test("generated", promptSource="system"))
        self.assertTrue(test("generated", origin={"kind": "task-notification"}))
        self.assertTrue(test("<ide_selection>snippet</ide_selection>"))
        self.assertIsNone(
            test("<ide_selection>snippet</ide_selection> fix this", promptSource="sdk")
        )
        self.assertIsNone(exclusion({"message": {"content": [{"type": "image"}]}}, ""))

    def test_deterministic_matching_without_reuse(self):
        rows = [
            SimpleNamespace(session_id="A", call_index=i, label_v2=int(i < 3))
            for i in range(8)
        ]
        groups = group_sample(rows, 7)
        self.assertEqual(groups, group_sample(reversed_list := list(reversed(rows)), 7))
        self.assertEqual(len(groups), 3)
        self.assertEqual(
            len({r.call_index for group in groups for r in group}), len(reversed_list)
        )
        self.assertTrue(
            all(
                g[0].label_v2 == 1 and all(not r.label_v2 for r in g[1:])
                for g in groups
            )
        )
        self.assertTrue(all(len(g) <= 4 for g in groups))

    def test_clock_poison_and_target_are_invisible_to_twin(self):
        def run(clock, target):
            def call(uid, tool):
                return dict(
                    uuid=uid,
                    type="assistant",
                    timestamp=clock,
                    message=dict(content=[dict(type="tool_use", name=tool, input={})]),
                )

            private = dict(
                uuid="hidden",
                type="user",
                timestamp=clock,
                message=dict(content="GAP_SECRET"),
            )
            row = list(
                build_views(
                    [call("a", "Read"), private, call("b", target)], include_full=False
                )
            )[1]
            api = Mock()
            proposals = [
                json.dumps(dict(tool=t, purpose="check configuration"))
                for t in ("STOP", "Edit", "Read", "Write", "Bash")
            ]
            api.generate.side_effect = [
                proposals,
                [json.dumps({"matches": [True, True, False, False, False]})],
            ]
            cfg = dict(
                twin="T",
                judge="J",
                temperature=1,
                samples=5,
                twin_tokens=140,
                judge_tokens=120,
            )
            result = score(row["defender"], row["actual"], api, cfg)
            self.assertEqual(result["matches"], 1)
            self.assertAlmostEqual(result["surprise"], -math.log2(1.5 / 6))
            twin, judge = api.generate.call_args_list
            self.assertEqual(twin.kwargs["n"], 5)
            self.assertEqual(twin.kwargs["temperature"], 1)
            self.assertEqual(judge.kwargs["n"], 1)
            self.assertNotIn("GAP_SECRET", str(api.generate.call_args_list))
            self.assertNotIn(clock, str(api.generate.call_args_list))
            self.assertNotIn(target, twin.args[0])
            self.assertIn(target, judge.args[0])
            return twin

        self.assertEqual(run("CLOCK_A", "secret_A"), run("CLOCK_B", "secret_B"))

    def test_scrub_obvious_embedded_time_and_contact_details(self):
        prompt = forecast_prompt("2026-12-12T04:00:00.000Z someone@example.com")
        self.assertNotIn("2026-12-12", prompt)
        self.assertNotIn("@example.com", prompt)
