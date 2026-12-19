"""Synthetic regressions for the event and partition rules in PREREG.md."""

import json
import tempfile
import unittest
from pathlib import Path

from traces import parse, session_id, split_ids


CANARY = (
    (Path(__file__).resolve().parents[1] / "README.md")
    .read_text(encoding="utf-8")
    .splitlines()[0]
)


def event(second, kind, **fields):
    return {"type": kind, "timestamp": f"2026-12-01T00:00:{second:06.3f}Z", **fields}


def user(second, content="hello", **fields):
    return event(second, "user", message={"content": content}, **fields)


def tool(payload):
    return {"type": "tool_use", "input": payload}


def call(second, **fields):
    return event(second, "assistant", message={"content": [tool({})]}, **fields)


def queue(second, operation):
    return event(second, "queue-operation", operation=operation)


class TraceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def log(self, *events, name="s"):
        path = self.root / f"{name}.jsonl"
        with path.open("w", encoding="utf-8") as stream:
            print(json.dumps({"type": "metadata", "canary": CANARY}), file=stream)
            for item in events:
                print(json.dumps(item, ensure_ascii=False), file=stream)
        return path

    def read(self, *events):
        return parse([self.log(*events)], "s", "dev")

    def test_anchor_required_and_simultaneous_tool_blocks(self):
        rows, audit = self.read(
            user(0),
            call(1),
            user(1),
            user(2),
            event(
                4,
                "assistant",
                message={
                    "content": [
                        {"type": "text", "text": "ignore"},
                        tool({"k": "é😀", "n": 7}),
                        tool({}),
                    ]
                },
            ),
        )
        self.assertEqual([r.call_index for r in rows], [1, 2, 3])
        self.assertEqual(
            [(r.gap_s, r.label, r.typed_ahead, r.reply_s) for r in rows],
            [(None, None, None, None), (3, 1, None, 0), (0, 0, 0, None)],
        )
        self.assertEqual(rows[1].input_chars, len('{"k":"é😀","n":7}'))
        self.assertEqual(audit["no_anchor"], 1)

    def test_mixed_result_resets_and_exclusions_do_not(self):
        rows, audit = self.read(
            call(0),
            user(1),
            user(2, [{"type": "text", "text": "hello"}, {"type": "tool_result"}]),
            user(3, isMeta=True),
            user(4, isCompactSummary=True),
            user(5, "  <command-name>"),
            user(6, "<local-command-output>"),
            user(
                7,
                [
                    {"type": "text", "text": "[Request "},
                    {"type": "text", "text": "interrupted by user]"},
                ],
            ),
            user(8, isSidechain=True),
            call(9, isSidechain=True),
            {"type": "mode"},
            event(10, "assistant", message={"content": "text"}),
            call(11),
            user(12, [{"type": "text", "text": "hello"}]),
            call(13),
        )
        self.assertEqual(
            [(r.gap_s, r.label, r.reply_s) for r in rows[1:]], [(9, 0, None), (2, 1, 1)]
        )
        self.assertEqual(audit["results"], 1)
        self.assertEqual(audit["excluded_user"], 5)
        self.assertEqual(audit["sidechain"], 2)
        self.assertEqual(audit["untimed_mode"], 1)

    def test_queue_submission_precedes_anchor_and_delivery_sets_reply_time(self):
        rows, _ = self.read(
            call(0),
            queue(1, "enqueue"),
            call(2),
            queue(4, "dequeue"),
            user(6),
            user(7),
            call(8),
            queue(9, "enqueue"),
            queue(11, "dequeue"),
            user(11),
            call(12),
            queue(13, "enqueue"),
            queue(16, "dequeue"),
            user(18.001),
            call(20),
        )
        self.assertEqual(
            [(r.label, r.typed_ahead, r.reply_s) for r in rows[1:]],
            [(0, 0, None), (1, 1, 4), (1, 0, 3), (1, None, 6.001)],
        )

    def test_fifo_removal_and_unresolved_lags(self):
        rows, audit = self.read(
            call(0),
            queue(1, "enqueue"),
            queue(4, "enqueue"),
            queue(5, "dequeue"),
            user(5),
            call(5),
            queue(6, "dequeue"),
            user(6),
            call(7),
            queue(8, "enqueue"),
            queue(9, "remove"),
            call(10),
            queue(11, "enqueue"),
            queue(12, "enqueue"),
            queue(13, "remove"),
            queue(17, "dequeue"),
            user(17),
            call(18),
        )
        self.assertEqual(
            [(r.label, r.typed_ahead) for r in rows[1:]],
            [(1, 1), (1, 0), (0, 0), (1, None)],
        )
        self.assertEqual(audit["ambiguous_remove"], 1)
        self.assertEqual(audit["unresolved_dequeue"], 1)

    def test_notifications_are_audited_without_changing_labels(self):
        notice = "<task-notification>done</task-notification>"
        rows, audit = self.read(
            call(0),
            user(1, notice),
            call(2),
            user(3, notice),
            user(4),
            call(5),
            user(6, notice),
            user(7, [{"type": "tool_result"}]),
            user(8),
            call(9),
        )
        self.assertEqual([r.label for r in rows[1:]], [1, 1, 1])
        self.assertEqual(audit["notification_messages"], 3)
        self.assertEqual(audit["notification_only_gaps"], 1)
        self.assertEqual([r.label_v2 for r in rows[1:]], [0, 1, 1])
        self.assertEqual([r.reply_v2_s for r in rows[1:]], [None, 2, 1])

    def test_queue_status_is_recomputed_on_v2(self):
        rows, _ = self.read(
            call(0),
            queue(1, "enqueue"),
            queue(4, "dequeue"),
            user(4, "<task-notification>done</task-notification>"),
            queue(5, "enqueue"),
            queue(6, "dequeue"),
            user(6),
            call(7),
        )
        r = rows[-1]
        self.assertEqual((r.label, r.reply_s, r.typed_ahead), (1, 4, 1))
        self.assertEqual((r.label_v2, r.reply_v2_s, r.typed_ahead_v2), (1, 6, 0))

    def test_dequeues_expire_at_anchors_and_excluded_users_consume_match(self):
        for barrier in [
            call(4),
            user(4, [{"type": "tool_result"}]),
            user(4, isMeta=True),
        ]:
            with self.subTest(barrier=barrier):
                rows, _ = self.read(
                    call(0),
                    queue(1, "enqueue"),
                    queue(4, "dequeue"),
                    barrier,
                    user(5),
                    call(6),
                )
                self.assertEqual(rows[-1].label, 1)
                self.assertIsNone(rows[-1].typed_ahead)

    def test_repeated_exports_same_id_stable_order_timezone_and_deduplication(self):
        first = self.log(
            user(0, isSidechain=True, sessionId="other"),
            call(5, sessionId="s", uuid="x"),
            call(1, sessionId="s"),
            user(5),
            name="a",
        )
        last = self.log(
            call(5, sessionId="s", uuid="x"),
            {**call(5), "timestamp": "2026-12-01T05:30:05+05:30"},
            name="b",
        )
        self.assertEqual(session_id(first), session_id(last))
        self.assertEqual(session_id(self.log(call(1), name="fallback")), "fallback")
        rows, audit = parse([last, first], "s", "test")
        self.assertEqual(
            [(r.gap_s, r.label) for r in rows], [(None, None), (4, 0), (0, 1)]
        )
        self.assertEqual(rows[-1].timestamp, "2026-12-01T00:00:05Z")
        self.assertTrue(all((r.session_id, r.split) == ("s", "test") for r in rows))
        self.assertEqual(audit["repeated_uuid"], 1)
        self.assertEqual(audit["timestamp_reversals"], 1)

    def test_hash_partition_groups_ids_before_halving(self):
        # SHA-256 prefixes for d, c, b, e, a are 18, 2e, 3e, 3f, ca.
        expected = {"dev": ["d", "c"], "test": ["b", "e", "a"]}
        self.assertEqual(split_ids("abccded"), expected)
        self.assertEqual(split_ids("edcba"), expected)

    def test_inconsistent_session_and_naive_time_raise(self):
        with self.assertRaisesRegex(ValueError, "Multiple session IDs"):
            self.read(call(0, sessionId="s"), call(1, sessionId="other"))
        with self.assertRaisesRegex(ValueError, "Missing timezone"):
            self.read({**call(0), "timestamp": "2026-12-01T00:00:00"})
