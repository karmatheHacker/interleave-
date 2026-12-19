"""Local CLI tests use temporary fabricated logs only."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import inspect_log
from frozen import A, B, CUTOFF
from source import CANARY


def event(second, kind, content):
    return {
        "sessionId": "private-session",
        "type": kind,
        "timestamp": f"2026-01-01T05:30:{second:02}+05:30",
        "message": {"content": content},
    }


def invoke(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        status = inspect_log.main(list(map(str, args)))
    return status, out.getvalue(), err.getvalue()


def cases(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class InspectLog(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.log = self.folder / "private-source.jsonl"
        self.out = self.folder / "private-output.jsonl"

    def write(self, *events):
        self.log.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")

    def test_offline_demo_is_repeatable(self):
        status, summary, err = invoke("--demo")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("Synthetic demo", summary)
        self.assertEqual((status, summary, err), invoke("--demo", "--out", self.out))
        records = cases(self.out)
        self.assertEqual(
            [r["verdict"] for r in records],
            ["insufficient_history", "below_threshold", "review"],
        )
        self.assertIsNone(records[0]["gap_s"])
        self.assertIsNone(records[0]["residual_s"])
        self.assertTrue(all(r["source"] == "synthetic" for r in records))
        self.assertEqual(len({r["id"] for r in records}), len(records))
        self.assertEqual(list(self.folder.iterdir()), [self.out])

    def test_no_labels_or_content_in_cases_or_terminal(self):
        result = event(
            0, "user", [{"type": "tool_result", "content": "private-result"}]
        )
        message = event(12, "user", "private-message")
        tool = dict(
            type="tool_use", name="private-tool", input={"k": "private-command"}
        )
        call = event(40, "assistant", [tool])
        self.write(result, message, call)
        status, summary, err = invoke(self.log, "--out", self.out)
        self.assertEqual((status, err), (0, ""))
        self.assertNotIn("private-", summary + self.out.read_text(encoding="utf-8"))
        self.write(result, call)
        second = self.folder / "second.jsonl"
        self.assertEqual(invoke(self.log, "--out", second), (status, summary, err))
        self.assertEqual(self.out.read_bytes(), second.read_bytes())
        (row,) = cases(self.out)
        self.assertEqual(
            set(row),
            {
                "canary",
                "id",
                "timestamp",
                "source",
                "actor_type",
                "confidence",
                "earliest_visible_at",
                "sensor",
                "scenario",
                "call_index",
                "gap_s",
                "input_chars",
                "residual_s",
                "cutoff_s",
                "verdict",
                "next_evidence",
            },
        )
        self.assertEqual(row["canary"], CANARY)
        self.assertRegex(row["id"], "^[a-f0-9]{64}$")
        self.assertEqual(row["timestamp"], "2026-01-01T00:00:40Z")
        self.assertEqual(row["earliest_visible_at"], row["timestamp"])
        self.assertEqual(
            (row["sensor"], row["scenario"], row["source"]), ("S1", "A", "claude_code")
        )
        self.assertEqual(row["gap_s"], 40)
        self.assertEqual(row["input_chars"], len('{"k":"private-command"}'))
        self.assertEqual(row["residual_s"], 40 - (A + B * row["input_chars"]))
        self.assertEqual(row["cutoff_s"], CUTOFF)
        self.assertIsNone(row["actor_type"])
        self.assertIsNone(row["confidence"])

    def test_inclusive_threshold_and_zero_gap(self):
        row = SimpleNamespace(
            session_id="session",
            call_index=2,
            timestamp="2026-01-01T00:00:00Z",
            gap_s=30,
            input_chars=17,
        )
        with patch.object(inspect_log, "CUTOFF", 30 - (A + B * 17)):
            self.assertEqual(inspect_log.case(row, "synthetic")["verdict"], "review")
            row.gap_s = 0
            self.assertEqual(
                inspect_log.case(row, "synthetic")["verdict"], "below_threshold"
            )

    def test_exclusive_output(self):
        self.write(event(1, "assistant", [{"type": "tool_use", "input": {}}]))
        self.out.write_text("private-contents", encoding="utf-8")
        for path in (self.log, self.out):
            original = path.read_bytes()
            status, out, err = invoke(self.log, "--out", path)
            self.assertNotEqual(status, 0)
            self.assertNotIn("private-", out + err)
            self.assertEqual(path.read_bytes(), original)

    def test_fail_closed_on_parse_errors_or_missing_input(self):
        def reject():
            status, out, err = invoke(self.log, "--out", self.out)
            self.assertNotEqual(status, 0)
            self.assertTrue(err)
            self.assertNotIn("private-", out + err)
            self.assertFalse(self.out.exists())

        reject()
        self.log.write_text("private-malformed", encoding="utf-8")
        reject()
        self.write(event(0, "user", "private-no-calls"))
        reject()
        call = event(1, "assistant", [{"type": "tool_use", "input": {}}])
        self.write(call, dict(call, sessionId="private-other"))
        reject()
        self.write(dict(call, timestamp="2026-01-01T00:00:00"))
        reject()
        self.write(dict(call, timestamp="private-bad-time"))
        reject()
        self.write(dict(call, isSidechain=True))
        reject()

    def test_requires_one_source_and_explicit_export_for_real_files(self):
        for args in ([], [self.log], [self.log, "--demo", "--out", self.out]):
            with self.assertRaises(SystemExit) as exc:
                invoke(*args)
            self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.out.exists())
