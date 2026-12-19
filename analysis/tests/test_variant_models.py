"""Poison in the outcome must never affect blind forecasts."""

import json
import unittest
from unittest.mock import Mock
from variant_models import prepare, v2, v3


class VariantTests(unittest.TestCase):
    def test_v2_no_target_and_three_equal_list_votes(self):
        api = Mock()
        api.generate.side_effect = [
            [json.dumps({"objectives": [t]}) for t in ["A", "B", "finish and wait"]],
            [json.dumps({"list_1": "yes", "list_2": "partly", "list_3": "no"})],
        ]
        cfg = dict(
            twin="T", judge="J", comparison=dict(objective_tokens=20, verdict_tokens=20)
        )
        result, samples = v2(
            api, cfg, "HISTORY", [{"tool": "Bash", "input": "SECRET_TARGET"}], "T"
        )
        self.assertEqual(result, 0.5)
        self.assertEqual(len(samples), 3)
        first, second = api.generate.call_args_list
        self.assertEqual((first.kwargs["n"], first.kwargs["temperature"]), (3, 1))
        self.assertNotIn("SECRET_TARGET", first.args[0])
        self.assertIn("HISTORY", first.args[0])
        self.assertNotIn("HISTORY", second.args[0])
        self.assertIn("SECRET_TARGET", second.args[0])
        self.assertEqual(second.kwargs["temperature"], 0)

    def test_v3_references_only_result_text_and_keeps_invalid_quote_rating(self):
        api = Mock()
        cfg = dict(twin="T", comparison={"novelty_tokens": 90})
        values = [
            (1, "tool_result", "missing input"),
            (2, "tool_result", "objective"),
            (3, "unexplained", ""),
        ]
        api.generate.return_value = [
            json.dumps(dict(rating=k, source=s, quote=q)) for k, s, q in values
        ]
        history = '{"tool":"Read","input":"objective"}\n{"result_of":1,"result":"Error: missing input"}'
        value, samples = v3(api, cfg, history, [{"tool": "Read", "input": "objective"}])
        self.assertEqual(value, 2)
        self.assertEqual([s["quote_verified"] for s in samples], [True, False, None])
        self.assertEqual(api.generate.call_args.kwargs["n"], 3)

    def test_incomplete_samples_never_become_scores(self):
        api = Mock()
        api.generate.return_value = ["{}"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            v3(api, {"twin": "T", "comparison": {"novelty_tokens": 90}}, "past", [])

    def test_credential_and_clock_masking(self):
        row = prepare(
            {
                "history": "2026-12-12T01:02:03Z",
                "window": [dict(tool="Write", input="a@example.org" + " " * 350)],
            }
        )
        self.assertNotIn("2026", row["history"])
        self.assertNotIn("example.org", row["window"][0]["input"])
        self.assertLessEqual(len(row["window"][0]["input"]), 300)
