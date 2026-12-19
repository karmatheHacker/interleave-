"""Construct the fixed dev sample. Eligibility and scoring are separate."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from source import RAW, REVISION
from traces import parse, records, ordered_events
from views import build_views


def priority(seed, purpose, sid, i):
    return sha256(f"{seed}|{purpose}|{sid}|{i}".encode()).digest()


def group_sample(rows, seed):
    """Distribute controls without replacement, in rounds if scarce."""

    def ordered(y):
        return sorted(
            (row for row in rows if row.label_v2 == y),
            key=lambda r: priority(seed, "within", r.session_id, r.call_index),
        )

    cases = ordered(1)
    controls = ordered(0)
    if not cases:
        return []
    return [
        [case, *controls[i : 3 * len(cases) : len(cases)]]
        for i, case in enumerate(cases)
    ]


def aligned(paths, sid):
    """Only the eligibility check sees timing metadata, never the forecaster."""
    boundaries = {}
    rows, _ = parse(paths, sid, "dev", boundaries=boundaries)
    # Ensure that every earlier native tool event was already observed at anchor time.
    positions = {}
    for _, e in ordered_events(paths, sid, Counter()):
        if e["type"] not in {"assistant", "user"}:
            continue
        content = e["message"]["content"]
        for i, b in enumerate(content if isinstance(content, list) else []):
            if e["type"] == "user" and b["type"] == "tool_result":
                positions[(e["uuid"], -1)] = len(positions)
                break
            if e["type"] == "assistant" and b["type"] == "tool_use":
                positions[(e["uuid"], i)] = len(positions)
    maximum = -1
    native_seen = set()
    safe = {}

    def stream():
        nonlocal maximum
        for path in paths:
            for _, e in records(path):
                if e["type"] not in {"assistant", "user"} or e.get("isSidechain"):
                    continue
                uid = e.get("uuid")
                if uid in native_seen and uid:
                    continue
                native_seen.add(uid)
                blocks = e["message"]["content"]
                for i, b in enumerate(blocks if isinstance(blocks, list) else []):
                    if e["type"] == "user" and b["type"] == "tool_result":
                        maximum = max(maximum, positions[(uid, -1)])
                        break
                    if e["type"] == "assistant" and b["type"] == "tool_use":
                        key = (uid, i)
                        safe[key] = maximum < positions[key]
                        maximum = max(maximum, positions[key])
                # No clock/queue/model metadata is passed to the builder.
                yield dict(type=e["type"], uuid=uid, message={"content": blocks})

    observed, eligible = set(), {}
    for view in build_views(stream(), include_full=False):
        key = view["key"]
        anchor, r = boundaries[key]
        observed.add(key)
        if anchor is None or not safe[key] or anchor != view["anchor"]:
            continue
        eligible[r.call_index] = (r, view["defender"], view["actual"])
    if observed != set(boundaries):
        raise RuntimeError("Native and timing call inventories differ")
    return eligible, sum(r.label is not None for r in rows) - len(eligible)


def gate(cfg):
    timing = json.loads(Path("results.json").read_text(encoding="utf8"))
    if timing["revision"] != REVISION:
        raise RuntimeError("Unexpected timing revision")
    manifest = json.loads(Path("sources.json").read_text(encoding="utf8"))
    ids = timing["split_ids"]["dev"]
    groups, audit = [], {}
    for sid in ids:
        paths = [
            RAW / "sessions" / "claude_code" / name
            for name in timing["audit"][sid]["files"]
        ]
        for p in paths:
            if (
                sha256(p.read_bytes()).hexdigest()
                != manifest["sha256"][p.relative_to(RAW).as_posix()]
            ):
                raise RuntimeError("Source mismatch on dev")
        eligible, dropped = aligned(paths, sid)
        sampled = group_sample([r for r, _, _ in eligible.values()], cfg["seed"])
        audit[sid] = dict(
            eligible=len(eligible),
            dropped=dropped,
            positives=len(sampled),
            sampled=sum(map(len, sampled)),
        )
        groups.extend([[eligible[r.call_index] for r in group] for group in sampled])

    def key(group):
        row = group[0][0]
        return priority(cfg["seed"], "gate", row.session_id, row.call_index)

    batch = [
        item
        for group in sorted(groups, key=key)[: cfg["gate_groups"]]
        for item in group
    ]
    batch.sort(
        key=lambda item: priority(
            cfg["seed"], "order", item[0].session_id, item[0].call_index
        )
    )
    if not batch or any(r.split != "dev" for r, _, _ in batch):
        raise RuntimeError("The replay gate is dev-only")
    return batch, audit, timing["dev_fit"]
