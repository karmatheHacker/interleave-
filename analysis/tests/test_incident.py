import unittest
import incident


def tool(i, time):
    return dict(
        index=i,
        type="ToolMessage",
        timestamp=f"2026-12-01T00:00:{time:02d}Z",
        tool_call={"example": "never-export"},
    )


class Incident(unittest.TestCase):
    def test_no_time(self):
        self.assertIsNone(incident.measure([dict(index=1, type="ToolMessage")]))
        self.assertIn("Skipped", incident.report(None))

    def test_strict_ten_threshold_and_frozen_rule(self):
        x = incident.measure([tool(0, 0), tool(1, 9), tool(2, 19), tool(3, 59)])
        self.assertEqual(
            x, dict(calls=4, under=1, gaps=3, flags=1, redactions_break_gaps=False)
        )
        self.assertNotIn("never-export", incident.report(x))

    def test_no_bridge(self):
        for middle in (
            dict(index=1, type="TextMessage", content="[redacted]"),
            dict(index=1, type="ToolMessage", tool_call_raw="[redacted-field]"),
        ):
            x = incident.measure([tool(0, 0), middle, tool(2, 50), tool(3, 51)])
            self.assertEqual(x["gaps"], 1)
            self.assertTrue(x["redactions_break_gaps"])
            self.assertEqual(x["flags"], 0)
        self.assertTrue(
            incident.measure([tool(0, 0), tool(8, 50)])["redactions_break_gaps"]
        )

    def test_missing_clock_and_partial_field(self):
        for clock in (None, "2026-12-01T00:00"):
            bad = {**tool(1, 3), "timestamp": clock}
            later = {**tool(3, 59), "tool_result": "value [redacted-x] recorded"}
            x = incident.measure([tool(0, 1), bad, tool(2, 30), later])
            self.assertEqual(x["gaps"], 1)
            self.assertEqual(x["flags"], 1)
            self.assertFalse(x["redactions_break_gaps"])
