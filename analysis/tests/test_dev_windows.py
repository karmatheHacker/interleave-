"""Only synthetic, in-memory sessions. No study artifacts or network required."""

import io
import json
from hashlib import sha256
from pathlib import Path
import unittest
from unittest.mock import patch

import dev_windows as windows


def event(uid, second, kind, content):
    return {
        "uuid": uid,
        "timestamp": f"2026-12-12T00:00:{second:02d}Z",
        "type": kind,
        "message": {"content": content},
    }


def tool(name, value):
    return {"type": "tool_use", "name": name, "input": {"path": value}}


def result(uid, second, text):
    return event(uid, second, "user", [{"type": "tool_result", "content": text}])


def sample(index, positive=0):
    return {
        "session_id": "synthetic",
        "call_index": index,
        "piloted": 0,
        "partially_read": 0,
        "label": positive,
        "label_v2": positive,
        "typed_ahead_v2": None if positive else 0,
    }


class DevWindowTests(unittest.TestCase):
    def reconstruct(self, events, selected):
        source = "".join(json.dumps(e) + "\n" for e in events)
        with patch.object(Path, "open", side_effect=lambda **_: io.StringIO(source)):
            windows._session_windows(Path("synthetic.jsonl"), "synthetic", selected)
        return selected

    def test_native_order_is_distinct_from_timing_index(self):
        # A later native event includes an earlier clock reading. The target
        # ranks third in timing order, but second in the actual transcript.
        events = [
            event("past", 1, "assistant", [tool("Read", "past")]),
            result("anchor", 3, "known result"),
            event("gap", 4, "user", "hidden instruction"),
            event(
                "target",
                5,
                "assistant",
                [{"type": "text", "text": "hidden plan"}, tool("Write", "界" * 400)],
            ),
            result("later", 6, "hidden output"),
            event("clock-reversal", 2, "assistant", [tool("Inspect", "future")]),
            event(
                "multi", 7, "assistant", [tool("Run", "next"), tool("Stop", "outside")]
            ),
        ]
        [item] = self.reconstruct(events, [sample(3, 1)])
        self.assertIn("known result", item["history"])
        for poison in ("hidden", "future", "界", "outside", "next"):
            self.assertNotIn(poison, item["history"])
        self.assertEqual(
            item["window"],
            [
                {"tool": "Write", "input": '{"path":"' + "界" * 291},
                {"tool": "Inspect", "input": '{"path":"future"}'},
                {"tool": "Run", "input": '{"path":"next"}'},
            ],
        )

    def test_short_end_windows_and_input_order(self):
        events = [
            event("past", 1, "assistant", [tool("A", "past")]),
            event("last", 2, "assistant", [tool("B", "one"), tool("C", "two")]),
        ]
        rows = self.reconstruct(events, [sample(3), sample(2)])
        self.assertEqual([r["call_index"] for r in rows], [3, 2])
        self.assertEqual(
            [[a["tool"] for a in r["window"]] for r in rows], [["C"], ["B", "C"]]
        )
        self.assertNotIn("two", rows[0]["history"])
        self.assertNotIn("one", rows[1]["history"])

    def test_misaligned_or_relabelled_frozen_target_aborts(self):
        events = [
            event("first", 1, "assistant", [tool("A", "past")]),
            event("target", 2, "assistant", [tool("B", "one")]),
        ]
        with self.assertRaisesRegex(RuntimeError, "no longer eligible"):
            self.reconstruct(events, [sample(1)])
        with self.assertRaisesRegex(RuntimeError, "metadata mismatch"):
            self.reconstruct(events, [sample(2, 1)])

    def test_only_missing_dev_paths_requested_and_digests_verified(self):
        # The filesystem and downloader are mocked. No directories are scanned.
        names = [f"sessions/claude_code/{s}.jsonl" for s in ("present", "absent")]
        manifest = json.dumps(
            {
                "dataset": windows.DATASET,
                "revision": windows.REVISION,
                "sha256": {n: sha256(n.encode()).hexdigest() for n in names},
            }
        )
        with (
            patch.object(Path, "read_text", return_value=manifest),
            patch.object(Path, "is_file", side_effect=[True, False, True]),
            patch.object(
                Path, "read_bytes", side_effect=[*(n.encode() for n in names), b"bad"]
            ),
            patch.object(windows, "snapshot_download") as download,
        ):
            paths = windows._sources(["present", "absent"])
            self.assertEqual(list(paths.values()), [windows.RAW / n for n in names])
            download.assert_called_once()
            self.assertEqual(download.call_args.kwargs["allow_patterns"], names[1:])
            self.assertEqual(download.call_args.kwargs["revision"], windows.REVISION)
            with self.assertRaisesRegex(ValueError, "Source mismatch"):
                windows._sources(["present"])

    def test_modified_cohort_rejected_before_loading_logs(self):
        with patch.object(
            Path, "read_text", return_value='{"split":"dev","eligibility":{}}'
        ):
            with self.assertRaisesRegex(ValueError, "original ordered"):
                windows.dev_ids()
        with patch.object(Path, "read_text", return_value="altered"):
            with self.assertRaisesRegex(ValueError, "V1 dev CSV"):
                windows._frozen_rows(["synthetic"])
