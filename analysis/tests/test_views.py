"""In-memory leakage and ordering tests for the context builder."""

import json
import unittest

from views import build_views


class NoClock(dict):
    def __getitem__(self, key):
        if key == "timestamp":
            raise AssertionError("Clock read during context construction")
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key == "timestamp":
            raise AssertionError("Clock read during context construction")
        return super().get(key, default)


def event(uid, role, content, **extra):
    return NoClock(
        type=role,
        uuid=uid,
        message={"content": content, "stop_reason": "HIDDEN_STOP"},
        timestamp="HIDDEN_CLOCK",
        **extra,
    )


def tool(n):
    return {
        "type": "tool_use",
        "name": "Read",
        "input": {"path": f"file_{n}"},
        "id": f"HIDDEN_ID_{n}",
    }


def call(n):
    return event(f"call_{n}", "assistant", [tool(n)])


def result(n, value):
    return {"type": "tool_result", "tool_use_id": f"HIDDEN_ID_{n}", "content": value}


def text(value):
    return {"type": "text", "text": value}


def lines(view):
    return [json.loads(line) for line in view.splitlines()]


class ViewTests(unittest.TestCase):
    def test_gap_target_and_future_poison_do_not_change_either_view(self):
        prefix = [
            event("u", "user", "original request"),
            event("a", "assistant", [text("past prose"), tool(0)]),
            event("r", "user", [result(0, "prior output")]),
        ]
        reference = list(build_views(prefix + [call(1)]))[-1]
        poison = event("poison", "user", "gap instruction")
        altered = list(
            build_views(
                prefix
                + [
                    poison,
                    event("q", "queue-operation", "queued text"),
                    event("p", "assistant", [text("response to gap instruction")]),
                    event(
                        "changed",
                        "assistant",
                        [text("plan"), tool(2), text("later"), tool(3)],
                    ),
                    event("future", "user", [result(2, "future result")]),
                    call(4),
                ]
            )
        )[1]
        self.assertEqual(altered["gap_users"], [poison])
        self.assertEqual(altered["key"], ("changed", 1))
        self.assertEqual(altered["anchor"], ("r", -1))
        self.assertEqual(
            altered["actual"], {"tool": "Read", "input": {"path": "file_2"}}
        )
        for view in ("defender", "full"):
            self.assertEqual(altered[view], reference[view])
            self.assertIn("prior output", altered[view])
            self.assertNotIn("file_2", altered[view])
            self.assertNotIn("gap instruction", altered[view])
        self.assertIn("original request", reference["full"])
        self.assertIn("past prose", reference["full"])
        self.assertNotIn("original request", reference["defender"])
        self.assertNotIn("past prose", reference["defender"])

    def test_block_boundary_and_lazy_iteration(self):
        def source():
            yield event("request", "user", "start")
            yield event(
                "a",
                "assistant",
                [
                    text("first plan"),
                    tool(1),
                    text("second plan"),
                    tool(2),
                    text("later"),
                ],
            )
            raise AssertionError("Read beyond the target")

        stream = build_views(source())
        first = next(stream)
        second = next(stream)
        self.assertEqual(
            (first["anchor"], first["defender"], first["full"]), (None, "", "")
        )
        self.assertEqual(first["key"], ("a", 1))
        self.assertEqual(second["anchor"], first["key"])
        self.assertEqual(second["key"], ("a", 3))
        self.assertEqual(second["gap_users"], [])
        self.assertIn("first plan", second["full"])
        self.assertNotIn("second plan", second["full"])
        self.assertNotIn("later", second["full"])
        for view in ("defender", "full"):
            self.assertIn("file_1", second[view])
            self.assertNotIn("file_2", second[view])

    def test_defender_ignores_hidden_turns_and_no_clock_is_read(self):
        events = [
            event("original", "user", [text("private instruction")]),
            event(
                "secret",
                "assistant",
                [
                    {"type": "thinking", "thinking": "HIDDEN_THOUGHT"},
                    text("private explanation"),
                ],
            ),
            event("side", "assistant", [tool(99)], isSidechain=True),
            call(1),
            call(1),
            event("ignore", "user", "private between calls", isMeta=True),
            event(
                "result",
                "user",
                [
                    text("private sibling"),
                    result(1, [text("result text"), text("next")]),
                    text("HIDDEN_TRAILING"),
                ],
            ),
            call(2),
        ]
        clean = [
            call(1),
            event("result", "user", [result(1, "result text\nnext")]),
            call(2),
        ]
        original = list(build_views(events))
        self.assertEqual(len(original), 2)
        row = original[-1]
        self.assertEqual(row["gap_users"], [])
        self.assertEqual(row["defender"], list(build_views(clean))[-1]["defender"])
        self.assertNotIn("private", row["defender"])
        self.assertIn("private instruction", row["full"])
        for view in ("defender", "full"):
            self.assertNotIn("HIDDEN", row[view])
            self.assertNotIn("file_99", row[view])
        blind = list(build_views(events, include_full=False))[-1]
        self.assertEqual(blind["full"], "")
        self.assertEqual(blind["defender"], row["defender"])

    def test_parallel_calls_keep_native_result_order_and_individual_limits(self):
        long_text = "界" * 1500 + "tail"
        target = list(
            build_views(
                [
                    call(1),
                    call(2),
                    event(
                        "r", "user", [result(2, long_text), result(1, "second\nline")]
                    ),
                    call(3),
                ]
            )
        )[-1]
        compact = lines(target["defender"])
        self.assertEqual([r["call"] for r in compact[:2]], [1, 2])
        self.assertEqual(compact[2], {"result_of": 2, "result": "界" * 1500})
        self.assertEqual(compact[3], {"result_of": 1, "result": "second\nline"})
        self.assertEqual(lines(target["full"])[2]["result"], long_text)
        self.assertEqual(target["anchor"], ("r", -1))

    def test_history_window_and_summary(self):
        stream = build_views(call(i) for i in range(1, 65))
        for number, row in enumerate(stream, 1):
            history = lines(row["defender"])
            if number <= 41:
                self.assertEqual(len(history), number - 1)
                continue
            self.assertEqual(len(history), 50)
            summary, recent = history[:10], history[10:]
            self.assertEqual(
                sum(r["tools"].get("Read", 0) for r in summary), number - 41
            )
            self.assertEqual(
                [r["call"] for r in recent], list(range(number - 40, number))
            )
            self.assertTrue(all("input" not in r for r in summary))
            self.assertEqual(len(lines(row["full"])), number - 1)
            if number == 42:
                self.assertEqual(summary[0]["earlier_calls"], [1, 1])
                self.assertEqual(summary[1]["earlier_calls"], [])
