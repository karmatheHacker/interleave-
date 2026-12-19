"""Local-only timing adapter. Never print, upload or export incident content."""

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from urllib.request import urlopen

from challenge import write
from inspect_log import case
from job_results import section
from source import CANARY
from traces import Row

REVISION = "62858fcf2725fe7b38872d538e973f38846ea744"
DIGEST = "6f2a5a50b53640bd779a198cef8a620f2d6e2bbaaf4a0dea9edac87a69fc3e4b"
URL = f"https://raw.githubusercontent.com/anthropics/mythos-5-incident-transcript/{REVISION}/transcript.jsonl"
LOCAL = Path(".cache/incident/transcript.jsonl")
RESULT = Path("incident_timing.json")


def source_bytes():
    if LOCAL.exists():
        raw = LOCAL.read_bytes()
    else:
        if os.environ.get("INTERLEAVE_OFFLINE") == "1":
            raise OSError("No local transcript")
        # Plain GET of the published artifact. No credentials and no request body.
        with urlopen(URL, timeout=120) as source:
            raw = source.read()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected source digest")
    if not LOCAL.exists():
        LOCAL.parent.mkdir(exist_ok=True, parents=True)
        with LOCAL.open("xb") as f:
            f.write(raw)
    return raw


def clock(event):
    value = event.get("timestamp")
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo is not None else None


def masked(value):
    return isinstance(value, str) and bool(
        re.fullmatch(r"\s*\[redacted[^]]*\]\s*", value, re.I)
    )


def measure(events):
    """Count tool rows including masked ones. Break, never bridge, missing observations."""
    if not any(e.get("type") == "ToolMessage" and clock(e) is not None for e in events):
        return None
    calls = under = gaps = flags = 0
    previous = index = None
    blocked = broken = False
    for e in events:
        here = e["index"]
        if index is not None and here <= index:
            raise ValueError("Non-increasing published index")
        missing = index is not None and here != index + 1
        index = here
        tool = e["type"] == "ToolMessage"
        if not tool and e["type"] != "TextMessage":
            raise ValueError("Unrecognized incident record")
        hidden = (
            masked(e.get("content"))
            or masked(e.get("tool_call_raw"))
            or masked(e.get("tool_result"))
        )
        if missing or hidden:
            if previous is not None:
                blocked = True
            previous = None
        if not tool:
            continue
        calls += 1
        if hidden:
            continue
        if not isinstance(e.get("tool_call"), dict):
            raise ValueError("Missing call input")
        now = clock(e)
        if now is None:
            previous = None
            continue
        if blocked:
            broken = True
            blocked = False
        gap = (now - previous).total_seconds() if previous is not None else None
        if gap is not None and gap < 0:
            raise ValueError("Clock reversal")
        previous = now
        # ToolMessage combines call and result. There is no separate completion clock.
        size = len(
            json.dumps(e["tool_call"], separators=(",", ":"), ensure_ascii=False)
        )
        row = Row("local", "local", calls, now.isoformat(), gap, None, size, None, None)
        verdict = case(row, "incident")["verdict"]
        if gap is not None:
            gaps += 1
            under += int(gap < 10)
            flags += int(verdict == "review")
    return dict(
        calls=calls, under=under, gaps=gaps, flags=flags, redactions_break_gaps=broken
    )


def run():
    raw = source_bytes()
    lines = (json.loads(line) for line in raw.splitlines() if line.strip())
    notice = next(lines)
    if CANARY.split()[-1] not in json.dumps(notice):
        raise ValueError("Missing benchmark exclusion header")
    return measure(list(lines))


def report(stats):
    title = f"## [Published incident](https://github.com/anthropics/mythos-5-incident-transcript/tree/{REVISION}) · timing only"
    if stats is None:
        return title + "\n\nNo usable tool timestamps. Skipped."
    fraction = (
        f"{stats['under']}/{stats['gaps']} ({stats['under'] / stats['gaps']:.2%})"
        if stats["gaps"]
        else "NA"
    )
    return "\n".join(
        [
            title,
            "",
            "| Published tool calls | Valid gaps under 10 s | Flagged pauses | Redactions break gaps |",
            "|---:|---:|---:|---|",
            f"| {stats['calls']:,} | {fraction} | {stats['flags']:,} | {'Yes' if stats['redactions_break_gaps'] else 'No'} |",
            "",
            "Each ToolMessage counts once, including masked rows. One clock covers the call and result, so gaps can include tool runtime. "
            "Intervals do not cross omitted indices, wholly masked records or missing or timezone-free tool clocks. "
            "Input lengths use the published compact JSON.",
        ]
    )


def main():
    if not RESULT.exists():
        try:
            outcome = run()
        except Exception as exc:
            raise SystemExit(
                "Local incident check stopped ("
                + type(exc).__name__
                + "). No content exported."
            ) from None
        write(
            dict(canary=CANARY, revision=REVISION, digest=DIGEST, summary=outcome),
            RESULT,
        )
    saved = json.loads(RESULT.read_bytes())
    if (saved["canary"], saved["revision"], saved["digest"]) != (
        CANARY,
        REVISION,
        DIGEST,
    ):
        raise ValueError("Invalid timing receipt")
    text = report(saved["summary"])
    section("incident", text)
    print(text)


if __name__ == "__main__":
    main()
