"""Support audit, restricted to dev metadata and two other raw harness formats."""

import json
from hashlib import sha256

import numpy as np
from dev_windows import dev_ids, _sources
from evidence import evaluate
from frozen import A, B
from source import RAW, DATASET, REVISION, snapshot_download
from traces import records, EXCLUDED

FILES = {
    "cursor": "sessions/cursor/debaa898-grafana-loki-monitoring.jsonl",
    "opencode": "sessions/opencode/ses_129b55f7effeSKRtimLg9wxpXa.json",
}


def provider():
    sources = _sources(dev_ids())
    totals = dict(
        sessions=len(sources),
        events=0,
        token_counts=0,
        request_start=0,
        response_end=0,
        both=0,
    )
    for path in sources.values():
        for _, e in records(path):
            if e.get("type") != "assistant" or e.get("isSidechain"):
                continue
            msg = e.get("message") or {}
            fields = {
                str(k).lower().replace("_", "")
                for obj in (e, msg)
                for k, v in obj.items()
                if v is not None
            }
            start = bool(
                fields
                & {
                    "requeststart",
                    "requeststarttime",
                    "requeststartedat",
                    "requeststarttimestamp",
                }
            )
            end = bool(
                fields
                & {
                    "responseend",
                    "responseendtime",
                    "responseendedat",
                    "responseendtimestamp",
                }
            )
            u = msg.get("usage") or {}
            totals["events"] += 1
            totals["token_counts"] += int("input_tokens" in u and "output_tokens" in u)
            totals["request_start"] += int(start)
            totals["response_end"] += int(end)
            totals["both"] += int(start and end)
    return totals


def opencode(messages, seed):
    events = []
    for message in messages:
        info = message["info"]
        if info["role"] == "user":
            text = "".join(
                p.get("text", "")
                for p in message["parts"]
                if p["type"] == "text" and not p.get("synthetic")
            )
            if text.strip() and not text.lstrip().startswith(EXCLUDED):
                events.append((info["time"]["created"], "message", 0))
        elif info["role"] == "assistant":
            for p in message["parts"]:
                if p["type"] != "tool":
                    continue
                state = p["state"]
                size = len(
                    json.dumps(
                        state["input"], ensure_ascii=False, separators=(",", ":")
                    )
                )
                events.append((state["time"]["start"], "call", size))
                if state["time"].get("end") is not None:
                    events.append((state["time"]["end"], "result", 0))
    anchor = None
    label = 0
    y, gap, size = [], [], []
    for t, kind, n in sorted(events, key=lambda z: z[0]):
        if kind == "message":
            label = 1
            continue
        if kind == "call" and anchor is not None:
            y.append(label)
            gap.append((t - anchor) / 1000)
            size.append(n)
        anchor, label = t, 0
    residual = np.asarray(gap) - (A + B * np.asarray(size))
    table = evaluate([0] * len(y), y, dict(gap=gap, residual=residual), seed=seed)
    return dict(
        table,
        harness="OpenCode",
        sessions=1,
        reason="User text and tool state times mapped. One session cannot support an estimate.",
    )


def audit(seed):
    if any(not (RAW / name).is_file() for name in FILES.values()):
        snapshot_download(
            DATASET,
            repo_type="dataset",
            revision=REVISION,
            allow_patterns=list(FILES.values()),
            token=False,
            local_dir=RAW,
        )
    cursor = RAW / FILES["cursor"]
    if any(
        e.get("timestamp") or e.get("message", {}).get("timestamp")
        for _, e in records(cursor)
    ):
        raise ValueError("Cursor schema has changed")
    entry = json.loads((RAW / FILES["opencode"]).read_text(encoding="utf8"))
    rows = [opencode(entry["messages"], seed)]
    for harness in ("Cursor", "Codex", "Pi"):
        present = harness == "Cursor"
        rows.append(
            dict(
                harness=harness,
                sessions=int(present),
                positives=None,
                gaps=None,
                status="unavailable",
                reason="No message timestamps."
                if present
                else "Raw directory contains only .gitkeep.",
            )
        )
    for row in rows:
        if row["sessions"]:
            row["sha256"] = sha256(
                (RAW / FILES[row["harness"].lower()]).read_bytes()
            ).hexdigest()
    return dict(harnesses=rows, provider=provider())


def markdown(report):
    p = report["provider"]
    lines = [
        "### Harness coverage and provider telemetry",
        "",
        "At the pinned Trace Commons revision, empty directories and missing clocks do not count as observed negatives.",
        "",
        "| Harness | Sessions | Positives | Gaps | AUROC | Reason |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for row in report["harnesses"]:
        cells = [
            str(row[k]) if row[k] is not None else "NA"
            for k in ("harness", "sessions", "positives", "gaps")
        ]
        lines.append("| " + " | ".join(cells + ["NA", row["reason"]]) + " |")
    lines.extend(
        [
            "",
            f"Across {p['sessions']} original dev sessions, {p['token_counts']:,} of {p['events']:,} "
            f"main-thread assistant events had input and output token counts. {p['both']:,} had "
            "both explicit request-start and response-end fields under the audited names. "
            "Token counts alone cannot recover the idle time between requests. "
            "The weak S2 result concerns successive assistant events. Actual provider performance remains unknown.",
        ]
    )
    return "\n".join(lines)
