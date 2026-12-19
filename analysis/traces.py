"""Read Claude Code JSONL without exporting message contents."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from cohort import exclusion

EXCLUDED = ("<command-", "<local-command", "[Request interrupted")
RELEVANT = {"assistant", "user", "queue-operation"}


@dataclass(frozen=True)
class Row:
    session_id: str
    split: str
    call_index: int
    timestamp: str
    gap_s: float | None
    label: int | None
    input_chars: int
    typed_ahead: int | None
    reply_s: float | None
    label_v2: int | None = None
    typed_ahead_v2: int | None = None
    reply_v2_s: float | None = None


def session_id(path: Path) -> str:
    """Only resolve identity here. Check every analyzed event against it later."""
    for _, event in records(path):
        if not event.get("isSidechain") and event.get("sessionId"):
            return event["sessionId"]
    return path.stem


def records(path):
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    event = json.loads(line)
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid JSON at {path.name} line {number}"
                    ) from exc
                yield number, event


def split_ids(ids):
    ordered = sorted(set(ids), key=lambda s: hashlib.sha256(s.encode()).digest())
    mid = len(ordered) // 2
    return {"dev": ordered[:mid], "test": ordered[mid:]}


def ordered_events(paths, sid, audit):
    events, seen = [], set()
    for path in sorted(paths):
        last = None
        for line, event in records(path):
            audit["lines"] += 1
            if event.get("isSidechain"):
                audit["sidechain"] += 1
                continue
            if event.get("sessionId") and event["sessionId"] != sid:
                raise ValueError(f"Multiple session IDs in {path.name} at line {line}")
            kind = event["type"]
            if not event.get("timestamp"):
                audit["untimed_" + kind] += 1
                continue
            if kind not in RELEVANT:
                continue
            uid = event.get("uuid")
            if uid and uid in seen:
                audit["repeated_uuid"] += 1
                continue
            if uid:
                seen.add(uid)
            when = datetime.fromisoformat(event["timestamp"])
            if when.tzinfo is None:
                raise ValueError(f"Missing timezone in {path.name} at line {line}")
            when = when.astimezone(timezone.utc)
            if last and when < last:
                audit["timestamp_reversals"] += 1
            last = when
            events.append((when, event))
    # Stable sort preserves filename and line order within tied timestamps.
    return sorted(events, key=lambda pair: pair[0])


class Queue:
    """No shared message key is required. Never turn a removal into a delivery."""

    def __init__(self, audit):
        self.waiting = deque()
        self.released = deque()
        self.audit = audit

    def update(self, t, op):
        self.audit["queue_" + op] += 1
        if op == "enqueue":
            self.waiting.append(t)
        elif op == "remove":
            if len(self.waiting) > 1:
                self.audit["ambiguous_remove"] += 1
                self.waiting = deque([None] * (len(self.waiting) - 1))
            elif self.waiting:
                self.waiting.popleft()
            else:
                self.audit["unpaired_remove"] += 1
        elif op == "dequeue":
            start = self.waiting.popleft() if self.waiting else None
            if start is None:
                self.audit["unresolved_dequeue"] += 1
            self.released.append(
                (t, None if start is None else (t - start).total_seconds())
            )

    def match(self, t):
        while self.released and (t - self.released[0][0]).total_seconds() > 2:
            self.released.popleft()
        if self.released:
            return self.released.popleft()[1]
        return None


def ahead(lags):
    if any(lag is not None and lag > 2 for lag in lags):
        return 1
    return None if None in lags else 0


def parse(paths, sid, split, *, boundaries=None):
    audit = Counter()
    queue = Queue(audit)
    rows = []
    anchor = first = None
    lags = []
    v2_lags = []
    first_v2 = anchor_key = None
    notifications = 0
    for t, event in ordered_events(paths, sid, audit):
        kind = event["type"]
        if kind == "queue-operation":
            queue.update(t, event["operation"])
            continue
        content = event["message"]["content"]
        if not isinstance(content, (str, list)):
            raise ValueError(f"Unexpected content type in {sid}")
        blocks = content if isinstance(content, list) else []
        if kind == "user":
            if any(b["type"] == "tool_result" for b in blocks):
                audit["results"] += 1
                anchor, first, lags = t, None, []
                anchor_key = (event.get("uuid"), -1)
                first_v2, v2_lags = None, []
                notifications = 0
                queue.released.clear()
                continue
            lag = queue.match(t)
            text = (
                content
                if isinstance(content, str)
                else "".join(b["text"] for b in blocks if b["type"] == "text")
            )
            if (
                event.get("isMeta")
                or event.get("isCompactSummary")
                or text.lstrip().startswith(EXCLUDED)
            ):
                audit["excluded_user"] += 1
                continue
            audit["deliveries"] += 1
            excluded = exclusion(event, text)
            if excluded:
                audit["v2_excluded_" + excluded] += 1
            else:
                audit["deliveries_v2"] += 1
                first_v2 = first_v2 or t
                v2_lags.append(lag)
            # Post-run format audit only. Preserve the registered labels.
            if text.strip().startswith("<task-notification>") and text.strip().endswith(
                "</task-notification>"
            ):
                audit["notification_messages"] += 1
                notifications += 1
            if lag is None:
                audit["unknown_lag"] += 1
            elif lag > 2:
                audit["lag_over_2s"] += 1
            first = first or t
            lags.append(lag)
            continue
        for index, block in enumerate(blocks):
            if block["type"] != "tool_use":
                continue
            if anchor and notifications and notifications == len(lags):
                audit["notification_only_gaps"] += 1
            size = len(
                json.dumps(block["input"], ensure_ascii=False, separators=(",", ":"))
            )
            rows.append(
                Row(
                    sid,
                    split,
                    len(rows) + 1,
                    t.isoformat().replace("+00:00", "Z"),
                    (t - anchor).total_seconds() if anchor else None,
                    int(bool(lags)) if anchor else None,
                    size,
                    ahead(lags) if anchor else None,
                    (first - anchor).total_seconds() if first and anchor else None,
                    int(bool(v2_lags)) if anchor else None,
                    ahead(v2_lags) if anchor else None,
                    (first_v2 - anchor).total_seconds()
                    if first_v2 and anchor
                    else None,
                )
            )
            key = (event.get("uuid"), index)
            if boundaries is not None:
                if not key[0] or key in boundaries:
                    raise ValueError("Missing or repeated replay key")
                boundaries[key] = (anchor_key, rows[-1])
            anchor_key = key
            anchor, first, lags = t, None, []
            first_v2, v2_lags = None, []
            notifications = 0
            queue.released.clear()
    audit["calls"] = len(rows)
    audit["no_anchor"] = sum(r.gap_s is None for r in rows)
    return rows, dict(sorted(audit.items()))
