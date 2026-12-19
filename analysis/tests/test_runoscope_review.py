"""Offline workflow checks. The native verifier boundary is mocked, not the scoring code."""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from subprocess import CompletedProcess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from inspect_log import DemoLog
import runoscope_review as rr


def write_events(path, events):
    events[0]["canary"] = rr.CANARY
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf8")


class RunoscopeReview(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.log = self.root / "private session.jsonl"
        self.trace = self.root / "capture.jsonl"
        self.receipt = self.root / "receipt.json"
        self.manifest = self.root / "pair.json"
        self.out = self.root / "review.json"
        self.receipt.write_text(json.dumps(dict(canary=rr.CANARY)), encoding="utf8")
        self.native = [e for _, e in rr.traces.records(DemoLog())]
        self.native[-1]["message"]["content"][0]["input"] = {"command": "private"}
        write_events(self.log, self.native)
        self.events = [
            dict(
                seq=i,
                timestamp=f"2026-01-01T00:00:{s:02}Z",
                kind=k,
                data={"line": "private"},
            )
            for i, (s, k) in enumerate(
                [
                    (0, "trace.header"),
                    (0, "process.start"),
                    (44, "process.stdout"),
                    (45, "private.kind"),
                    (46, "process.stderr"),
                    (47, "process.exit"),
                ],
                1,
            )
        ]
        self.events[0]["data"] = dict(schema_version="runo.trace.v1", mode="record")
        write_events(self.trace, self.events)
        self.bind = [
            "bind",
            "--trace",
            self.trace,
            "--log",
            self.log,
            "--receipt",
            self.receipt,
        ]
        self.review = ["review", "--out", self.out]
        self.signature = "unsigned"
        self.bad_chain = False
        self.failure = 0
        self.enterContext(patch.object(rr.shutil, "which", return_value=sys.executable))
        self.process = self.enterContext(
            patch.object(rr.subprocess, "run", side_effect=self.verify)
        )

    def verify(self, cmd, **opts):
        self.assertFalse(opts["shell"])
        self.assertEqual(cmd[0], str(Path(sys.executable).resolve()))
        h = "sha256:" + rr.digest(self.trace)
        if cmd[1] == "verify":
            self.assertEqual(cmd[2:], [str(self.trace), "--json"])
            text = json.dumps(
                dict(hash_chain_valid=not self.bad_chain, trace_file_sha256=h)
            )
        else:
            self.assertEqual(
                cmd[1:5], ["receipt", "verify", str(self.trace), str(self.receipt)]
            )
            text = f"receipt: valid\nsignature: {self.signature}\nfile sha256: {h}\n"
        return CompletedProcess(cmd, self.failure, stdout=text.encode())

    def invoke(self, args, good=True):
        args = [*args, "--manifest", self.manifest]
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = rr.main(list(map(str, args)))
        self.assertNotIn("private", output.getvalue())
        self.assertEqual(code, 0 if good else 1, output.getvalue())
        return output.getvalue()

    def test_pair_reverify_and_review(self):
        self.invoke(self.bind)
        manifest = json.loads(self.manifest.read_bytes())
        self.assertEqual(manifest["files"]["log"], self.log.name)
        message = self.invoke(self.review)
        self.assertIn("1 flagged", message)
        self.assertEqual(self.process.call_count, 4)
        doc = json.loads(self.out.read_bytes())
        self.assertEqual(doc["canary"], rr.CANARY)
        self.assertFalse(doc["log_digest_recorded"])
        self.assertEqual(doc["evidence_sha256"], manifest["evidence_sha256"])
        self.assertEqual((doc["calls"], doc["gaps"], doc["flagged"]), (3, 2, 1))
        flag = doc["flags"][0]
        self.assertEqual(flag["gap_s"], 42.0)
        self.assertEqual([x["seq"] for x in flag["nearby"]], [3, 5])
        self.assertEqual([x["offset_s"] for x in flag["nearby"]], [-1, 1])
        for forbidden in (
            "private",
            "synthetic",
            str(self.root),
            "sessionId",
            "command",
        ):
            self.assertNotIn(forbidden, json.dumps(doc))
        self.invoke(self.review, False)
        self.assertEqual(json.loads(self.out.read_bytes()), doc)

    def test_recorded_digest(self):
        self.events[2]["data"]["line"] = rr.MARKER + rr.digest(self.log)
        write_events(self.trace, self.events)
        self.invoke(self.bind)
        self.invoke(self.review)
        self.assertTrue(json.loads(self.out.read_bytes())["log_digest_recorded"])

    def test_reject_duplicate_or_wrong_marker(self):
        self.events[2]["data"]["line"] = rr.MARKER + "0" * 64
        write_events(self.trace, self.events)
        self.assertIn("mismatch", self.invoke(self.bind, False))
        self.events[2]["data"]["line"] = rr.MARKER + rr.digest(self.log)
        self.events[3]["kind"] = "process.stdout"
        self.events[3]["data"]["line"] = self.events[2]["data"]["line"]
        write_events(self.trace, self.events)
        self.assertIn("Multiple", self.invoke(self.bind, False))
        self.assertFalse(self.manifest.exists())

    def test_reject_changed_artifacts_before_subprocess(self):
        self.invoke(self.bind)
        for path in (self.trace, self.receipt, self.log):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            self.assertIn("changed", self.invoke(self.review, False))
            path.write_bytes(original)
        self.assertEqual(self.process.call_count, 2)
        self.assertFalse(self.out.exists())

    def test_reject_manifest_traversal_and_metadata_change(self):
        self.invoke(self.bind)
        manifest = json.loads(self.manifest.read_bytes())
        for name in ("../other", "/absolute", "C:/other", r"..\private"):
            manifest["files"]["log"] = name
            self.manifest.write_text(json.dumps(manifest))
            self.invoke(self.review, False)
        self.assertEqual(self.process.call_count, 2)
        manifest["files"]["log"] = self.log.name
        manifest["runoscope"] = "untrusted"
        self.manifest.write_text(json.dumps(manifest))
        self.assertIn("mismatch", self.invoke(self.review, False))
        self.assertFalse(self.out.exists())

    def test_reject_unaligned_and_untimed_native_events(self):
        for time in ("2026-01-01T00:00:50Z", "2026-01-01T00:00:02", None):
            self.native[1]["timestamp"] = time
            write_events(self.log, self.native)
            self.invoke(self.bind, False)
        self.assertFalse(self.manifest.exists())

    def test_reject_incomplete_trace(self):
        write_events(self.trace, self.events[:-1])
        self.assertIn("boundaries", self.invoke(self.bind, False))
        self.events[1]["kind"] = "unknown"
        write_events(self.trace, self.events)
        self.invoke(self.bind, False)
        self.assertFalse(self.manifest.exists())

    def test_reject_bad_chain_and_verifier_error(self):
        self.bad_chain = True
        self.invoke(self.bind, False)
        self.bad_chain = False
        self.invoke(self.bind)
        self.failure = 1
        self.invoke(self.review, False)
        self.assertFalse(self.out.exists())

    def test_pinned_key_cannot_be_downgraded(self):
        key = self.root / "pinned.pub"
        key.write_text(rr.CANARY)
        pin = ["--public-key", key]
        self.invoke(self.bind + pin, False)
        self.signature = "valid ed25519"
        self.invoke(self.bind + pin)
        self.invoke(self.review, False)
        self.invoke(self.review + pin)
        self.assertEqual(
            self.process.call_args.args[0][-2:], ["--public-key", str(key)]
        )
        self.assertEqual(
            json.loads(self.out.read_bytes())["signature"], "Ed25519, pinned key"
        )
