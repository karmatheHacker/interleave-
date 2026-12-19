"""Strictly pre-message conversation views for the independent content experiment."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import csv
from hashlib import sha256
import io
from pathlib import Path
import re

import cohort
from dev_windows import dev_ids, _sources
from frozen import A, B
from source import inventory, MANIFEST
from surprise import compact, sanitized
from traces import ordered_events, parse, EXCLUDED
from views import _result_text

SEED = 20261215
ARCHIVE = "e5511793cf9eb123a0644a5c4c70ea80acdd097e9bb37dfb8f5f4c832936b457"
SOURCES = "77c60790f0e3b9b7311714e6a7c1a304f599a031b5626a83da6dca89bb62a69f"


def redact(s):
    """Remove common identifiers, contacts, secret formats and encoded binary."""
    s = sanitized(re.sub(r"[a-zA-Z0-9_+/=-]{72,}", "[LONG VALUE]", s))
    s = re.sub(r"(?i)(?:https?|ssh|ftp)://[^\s\"'<>]+", "[URL]", s)
    s = re.sub(r"(?i)(?:[a-z]:)?[/\\]+(?:users|home)[/\\]+[^/\\\s\"']+", "[HOME]", s)
    s = re.sub(r"(?i)\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", "[ID]", s)
    s = re.sub(
        r"(?i)\b(?:token|secret|passphrase|cookie|authorization|client_secret)[\"'\\ :=]+[^\s,;\"']+",
        "[SECRET]",
        s,
    )
    s = re.sub(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])", "[IP]", s)
    return re.sub(r"[a-zA-Z0-9_+/=-]{72,}", "[LONG VALUE]", s)


def rank(purpose, sid, index):
    return sha256(f"{SEED}|{purpose}|{sid}|{index}".encode()).hexdigest()


@dataclass(frozen=True)
class Unit:
    sid: str
    target: int
    control: int | None
    split: str

    @property
    def key(self):
        return rank("unit", self.sid, self.target)


def sample():
    raw = Path("rows.csv").read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != ARCHIVE:
        raise ValueError("Timing archive changed")
    stream = io.StringIO(raw.decode())
    next(stream)
    archive = defaultdict(list)
    for r in csv.DictReader(stream):
        archive[r["session_id"]].append(r)
    selected = []
    for sid, rows in archive.items():
        yes, no = (
            [int(r["call_index"]) for r in rows if r["label_v2"] == v]
            for v in ("1", "0")
        )
        yes.sort(key=lambda i: rank("pilot", sid, i))
        for j, i in enumerate(yes):
            if no and not j % len(no):
                cycle = j // len(no)
                controls = sorted(no, key=lambda n: rank(f"controls-{cycle}", sid, n))
            selected.append(
                Unit(sid, i, controls[j % len(no)] if no else None, rows[0]["split"])
            )
    selected.sort(key=lambda u: rank("pilot", u.sid, u.target))
    return selected, archive


def pilot(units):
    selected = [u for u in units if u.split == "dev"][:60]
    if len(selected) != 60 or any(u.control is None for u in selected):
        raise ValueError("Incomplete paired dev pilot")
    return selected


def summary(history):
    """Retain the first prompt separately when it has aged out of the 30-event tail."""
    old = history[:-30]
    if not old:
        return list(history)
    sections = []
    first = next((i for i, e in enumerate(old) if e["role"] == "user"), None)
    if first is not None:
        sections.append({"first_prompt": old[first]["content"]})
    bins = []
    for i in range(10):
        part = old[len(old) * i // 10 : len(old) * (i + 1) // 10]
        if not part:
            continue
        tools = Counter(
            b["tool"]
            for e in part
            if e["role"] == "assistant"
            for b in e["content"]
            if "tool" in b
        )
        users = [e["content"][:100] for e in part if e["role"] == "user"]
        assistant = [
            b["text"][:100]
            for e in part
            if e["role"] == "assistant"
            for b in e["content"]
            if "text" in b
        ]
        bins.append(
            dict(
                tools=tools,
                results=sum(e["role"] == "result" for e in part),
                requests=users[:1] + (users[-1:] if len(users) > 1 else []),
                last_assistant=assistant[-1:],
            )
        )
    return sections + [dict(earlier_in_order=bins)] + history[-30:]


def messages(blocks):
    return "".join(
        b["text"] if b["type"] == "text" else "[attachment]"
        for b in blocks
        if b["type"] in ("text", "image", "document")
    )


def reconstruct(events, targets):
    """Snapshot at the first delivery or negative anchor. No target blocks in predictors."""
    events_seen = []
    calls = []
    found = {}
    anchor = None
    pending = []
    for t, e in events:
        role = e["type"]
        if role not in ("assistant", "user") or e.get("isSidechain"):
            continue
        content = e["message"]["content"]
        blocks = (
            content
            if isinstance(content, list)
            else [{"type": "text", "text": content}]
        )
        if role == "user":
            results = [b for b in blocks if b["type"] == "tool_result"]
            if results:
                visible = []
                for b in blocks:
                    if b["type"] == "tool_result":
                        visible.append(
                            {
                                "result": redact(
                                    _result_text(b.get("content", ""))[:1500]
                                )[:1500]
                            }
                        )
                    elif b["type"] == "text":
                        visible.append({"text": redact(b["text"])})
                events_seen.append({"role": "result", "content": visible})
                anchor = (len(events_seen), t)
                pending = []
                continue
            text = "".join(b["text"] for b in blocks if b["type"] == "text")
            valid = not (
                e.get("isMeta")
                or e.get("isCompactSummary")
                or text.lstrip().startswith(EXCLUDED)
                or cohort.exclusion(e, text)
            )
            visible = redact(messages(blocks))
            if valid:
                pending.append((len(events_seen), t, visible))
            if visible:
                events_seen.append(
                    {"role": "user" if valid else "context", "content": visible}
                )
            continue
        # Preserve grouping of blocks within a message, even for parallel calls.
        message = []
        anchor_blocks = 0
        for b in blocks:
            if b["type"] == "text":
                message.append(dict(text=redact(b["text"])))
                continue
            if b["type"] != "tool_use":
                continue
            i = len(calls) + 1
            args = compact(b["input"])
            call = {"tool": redact(b.get("name", "unknown")), "input": redact(args)}
            calls.append({"tool": call["tool"], "input": redact(args[:300])[:300]})
            if i in targets:
                if anchor is None:
                    raise ValueError("Missing preceding anchor")
                count, previous = anchor
                if pending:
                    count, delivered, actual = pending[0]
                else:
                    actual = None
                prefix = events_seen[:count]
                if not pending and count > len(events_seen):
                    # A control immediately follows a sibling call within this message.
                    prefix = events_seen + [
                        dict(role="assistant", content=message[:anchor_blocks])
                    ]
                elif not pending and prefix[-1]["role"] == "assistant":
                    # A previous assistant event may have prose after its final call.
                    last = prefix[-1]["content"]
                    stop = max(k for k, item in enumerate(last) if "tool" in item)
                    prefix[-1] = dict(role="assistant", content=last[: stop + 1])
                found[i] = dict(
                    prefix=summary(prefix),
                    actual=actual,
                    count=len(pending),
                    reply=(delivered - previous).total_seconds() if pending else None,
                    gap=(t - previous).total_seconds(),
                    timestamp=t,
                    size=len(args),
                )
            message.append(call)
            anchor = (len(events_seen) + 1, t)
            anchor_blocks = len(message)
            pending = []
        if message:
            events_seen.append(dict(role="assistant", content=message))
    if targets != set(found):
        raise ValueError("Incomplete context reconstruction")
    for index, item in found.items():
        item["window"] = calls[index - 1 : index + 2]
    return found


def batch(units, archive, *, dev_only):
    if sha256(MANIFEST.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != SOURCES:
        raise ValueError("Unexpected data source")
    ids = {u.sid for u in units}
    if dev_only:
        if not ids <= set(dev_ids()) or not all(u.split == "dev" for u in units):
            raise ValueError("Non-development session before gate")
        groups = {s: [p] for s, p in _sources(sorted(ids)).items()}
    else:
        groups, _ = inventory()
    cases = {}
    for sid in sorted(ids):
        paths = groups[sid]
        targets = {
            i
            for u in units
            if u.sid == sid
            for i in (u.target, u.control)
            if i is not None
        }
        rows, _ = parse(paths, sid, archive[sid][0]["split"])
        views = reconstruct(ordered_events(paths, sid, Counter()), targets)
        if len(rows) != len(archive[sid]):
            raise ValueError("Call inventory changed")
        for i, v in views.items():
            r, orig = rows[i - 1], archive[sid][i - 1]
            for key in (
                "call_index",
                "timestamp",
                "gap_s",
                "label_v2",
                "input_chars",
                "reply_v2_s",
                "typed_ahead_v2",
            ):
                val = getattr(r, key)
                if (str(val) if val is not None else "") != orig[key]:
                    raise ValueError("Different archived " + key)
            if (
                r.timestamp != v["timestamp"].isoformat().replace("+00:00", "Z")
                or r.label_v2 != int(v["count"] > 0)
                or r.gap_s != v["gap"]
                or r.reply_v2_s != v["reply"]
                or r.input_chars != v["size"]
            ):
                raise ValueError("Context disagrees with frozen timing row")
            cases[sid, i] = dict(
                prefix=v["prefix"],
                actual=v["actual"],
                window=v["window"],
                count=v["count"],
                lag={0: "no", 1: "yes", None: "unknown"}[r.typed_ahead_v2],
                residual=r.gap_s - (A + B * r.input_chars),
            )
    return [(u, cases[u.sid, u.target], cases.get((u.sid, u.control))) for u in units]
