from datetime import datetime, timedelta, timezone
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from content_view import reconstruct, summary, redact
from content_probe import calibration, forecast, predict, private_export, experiment


def stream(suffix, real="FOCAL"):
    def call(v):
        return dict(type="tool_use", name="Read", input={"arg": v})

    def user(text):
        return dict(type="user", message=dict(content=text))

    def ai(*blocks):
        return dict(type="assistant", message=dict(content=list(blocks)))

    events = [
        user("FIRST"),
        ai(dict(type="thinking", thinking="PRIVATE"), call("prior")),
        user([dict(type="tool_result", content="result " * 450 + "TAIL")]),
        ai(dict(type="text", text="earlier prose")),
        user(real),
        user("second message" + suffix),
        ai(
            dict(type="text", text="response" + suffix),
            call("actual" + suffix),
            dict(type="text", text="between" + suffix),
            call("sibling" + suffix),
        ),
        ai(call("end" + suffix)),
    ]
    return [
        (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=i), e)
        for i, e in enumerate(events)
    ]


class Content(unittest.TestCase):
    def test_no_focal_or_future_leakage(self):
        a = reconstruct(stream("sentinel"), {2, 3})[2]
        b = reconstruct(stream("MUTATION"), {2})[2]
        c = reconstruct(stream("sentinel", "replacement"), {2})[2]
        for branch in ("A", "C"):
            prompt = forecast(a, branch)
            self.assertEqual(prompt, forecast(b, branch))
            for hidden in ("sentinel", "second message", "PRIVATE", "TAIL"):
                self.assertNotIn(hidden, prompt)
            self.assertIn("FIRST", prompt)
            self.assertIn("earlier prose", prompt)
            self.assertIn("prior", prompt)
        self.assertEqual(len(a["prefix"][2]["content"][0]["result"]), 1500)
        self.assertIn("FOCAL", forecast(a, "A"))
        self.assertNotIn("FOCAL", forecast(a, "C"))
        self.assertEqual(forecast(a, "C"), forecast(c, "C"))
        self.assertEqual(a["count"], 2)
        self.assertEqual(len(a["window"]), 3)
        self.assertNotEqual(a["window"], b["window"])

    def test_control_stops_at_preceding_sibling(self):
        a = reconstruct(stream("X"), {3})[3]
        text = forecast(a, "control")
        self.assertIn("actualX", text)
        for hidden in ("betweenX", "siblingX", "endX"):
            self.assertNotIn(hidden, text)
        with self.assertRaises(ValueError):
            forecast(a, "A")

    def test_control_excludes_trailing_text_in_preceding_message(self):
        original = stream("X")
        mutated = stream("X")
        mutated[-2][1]["message"]["content"].append(
            {"type": "text", "text": "post-anchor"}
        )
        a, b = [reconstruct(events, {4})[4] for events in (original, mutated)]
        self.assertEqual(forecast(a, "control"), forecast(b, "control"))
        self.assertIn("siblingX", forecast(b, "control"))

    def test_older_order_and_redaction(self):
        h = [dict(role="user", content="FIRST")] + [
            dict(role="assistant", content=[{"text": str(i)}]) for i in range(41)
        ]
        s = summary(h)
        self.assertEqual(s[0], {"first_prompt": "FIRST"})
        self.assertEqual(s[-30:], h[-30:])
        self.assertNotIn("demo@example.com", redact("demo@example.com"))
        self.assertNotIn("personal", redact("/home/personal/document"))

    def test_gate_is_inclusive_and_requires_every_control(self):
        rows = [dict(a=3, c=0, control=3, split="dev") for _ in range(60)]
        self.assertTrue(calibration(rows, "m")["passed"])
        for r in rows[:31]:
            r["control"] = 2
        self.assertFalse(calibration(rows, "m")["passed"])
        rows[0]["control"] = None
        with self.assertRaises(ValueError):
            calibration(rows, "m")

    def test_judge_receives_only_outcome_and_forecasts(self):
        sent = []

        class Api:
            def generate(self, prompt, **kwargs):
                sent.append(prompt)
                if kwargs["n"] == 3:
                    return [json.dumps({"objectives": ["Inspect work"]})] * 3
                return [
                    json.dumps({"list_1": "yes", "list_2": "partly", "list_3": "no"})
                ]

        case = reconstruct(stream("SENTINEL"), {2})[2]
        score, _, _ = predict(Api(), "m", case, "A")
        self.assertEqual(score, 3)
        self.assertNotIn("SENTINEL", sent[0])
        self.assertNotIn("FOCAL", sent[1])
        self.assertNotIn("earlier prose", sent[1])
        self.assertIn("actualSENTINEL", sent[1])

    def test_stronger_stops_even_on_success(self):
        cases = [
            [
                ({"a": s, "c": 1, "control": s, "split": "dev"}, [{"key": str(i)}], {})
                for i in range(60)
            ]
            for s in [2, 5]
        ]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            api = type("Api", (), {"spent_usd": 0, "reserved_usd": 0})()
            with (
                patch("content_probe.CACHE", folder),
                patch("content_probe.OUT", folder / "out.json"),
                patch("content_probe.sample", return_value=([], {})),
                patch("content_probe.pilot", return_value=[]),
                patch("content_probe.batch", return_value=[]) as b,
                patch("content_probe.private_export", return_value=40),
                patch("content_probe.score", side_effect=cases),
            ):
                result = experiment(
                    api, dict(cap_usd=15, fast="mini", strong="full", workers=1)
                )
            self.assertNotIn("analysis", result)
            self.assertEqual(b.call_count, 1)
            self.assertEqual(private_export(cases[1], folder), 40)
