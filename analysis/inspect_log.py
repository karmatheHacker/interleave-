"""Offline triage of one Claude Code JSONL session using the frozen timing rule."""

import argparse
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

import traces
from frozen import A, B, CUTOFF
from source import CANARY

GUIDANCE = {
    "review": "Check delivery and queue timestamps, tool latency and automated events.",
    "below_threshold": "Check independent records if supervision matters. Short gaps can hide it.",
    "insufficient_history": "Find a preceding timestamped tool call or result.",
}


class DemoLog:
    """File-like source for the same parser. No raw demo logs on disk."""

    name = stem = "synthetic"

    def open(self, *, encoding):
        lines = []
        for second, kind in (
            (0, "assistant"),
            (1, "user"),
            (2, "assistant"),
            (3, "user"),
            (45, "assistant"),
        ):
            block = (
                {"type": "tool_use", "input": {}}
                if kind == "assistant"
                else {"type": "tool_result"}
            )
            event = dict(
                sessionId=self.stem,
                type=kind,
                timestamp=f"2026-01-01T00:00:{second:02}Z",
                message={"content": [block]},
            )
            lines.append(json.dumps(event))
        return io.StringIO("\n".join(lines))


def case(row, source):
    """Explicit allowlist of fields. Delivery labels never enter the score."""
    identity = json.dumps([source, row.session_id, row.call_index, row.timestamp])
    residual = None
    verdict = "insufficient_history"
    if row.gap_s is not None:
        residual = row.gap_s - (A + B * row.input_chars)
        verdict = "review" if residual >= CUTOFF else "below_threshold"
    return dict(
        canary=CANARY,
        id=hashlib.sha256(identity.encode()).hexdigest(),
        timestamp=row.timestamp,
        source=source,
        actor_type=None,
        confidence=None,
        earliest_visible_at=row.timestamp,
        sensor="S1",
        scenario="A",
        call_index=row.call_index,
        gap_s=row.gap_s,
        input_chars=row.input_chars,
        residual_s=residual,
        cutoff_s=CUTOFF,
        verdict=verdict,
        next_evidence=GUIDANCE[verdict],
    )


def summary(cases, demo):
    counts = Counter(c["verdict"] for c in cases)
    title = "Synthetic demo" if demo else "Local Claude Code log"
    print(f"{title} | S1 timing | Scenario A")
    print(
        f"{len(cases)} calls | {counts['review']} for review | "
        f"{counts['below_threshold']} below threshold | "
        f"{counts['insufficient_history']} with insufficient history"
    )
    reviews = [c for c in cases if c["verdict"] == "review"]
    for item in reviews[:3]:
        print(
            f"Review call {item['call_index']} at {item['timestamp']}  "
            f"gap {item['gap_s']:.2f}s  residual {item['residual_s']:.2f}s"
        )
    if len(reviews) > 3:
        print(f"{len(reviews) - 3} more calls flagged in the export.")
    print(GUIDANCE["review" if reviews else cases[-1]["verdict"]])
    print("Timing alone cannot identify a person or establish intent.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument(
        "log", type=Path, nargs="?", help="one local Claude Code JSONL file"
    )
    choice.add_argument(
        "--demo", action="store_true", help="use an in-memory synthetic session"
    )
    parser.add_argument("--out", type=Path, help="new JSONL file (optional for --demo)")
    args = parser.parse_args(argv)
    if not args.demo and args.out is None:
        parser.error("--out is required for a local log")

    log = DemoLog() if args.demo else args.log
    try:
        if not args.demo and not log.is_file():
            raise OSError
        rows, _ = traces.parse([log], traces.session_id(log), "local")
    except OSError:
        print("Cannot read the input file.", file=sys.stderr)
        return 1
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        # Parser errors can include a private session ID, path or literal value.
        print(
            "Invalid log. Use one Claude Code session with timezone-aware timestamps.",
            file=sys.stderr,
        )
        return 1
    if not rows:
        print("No timestamped main-session tool calls found.", file=sys.stderr)
        return 1

    source = "synthetic" if args.demo else "claude_code"
    cases = [case(row, source) for row in rows]
    if args.out is not None:
        try:
            with args.out.open("x", encoding="utf-8", newline="\n") as stream:
                for item in cases:
                    stream.write(json.dumps(item, allow_nan=False) + "\n")
        except FileExistsError:
            print("Output already exists. Choose a new file.", file=sys.stderr)
            return 1
        except OSError:
            print(
                "Could not write the export. Check for a partial file.", file=sys.stderr
            )
            return 1
    summary(cases, args.demo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
