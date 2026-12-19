"""Leakage-controlled views of a Claude Code session in native record order.

The only forecast input is the defender string. Full context is for local
comparisons. The remaining fields identify calls and support offline scoring.
"""

from __future__ import annotations

import json
from collections import Counter, deque
from collections.abc import Iterable, Iterator


KEEP_CALLS = 40
SUMMARY_LINES = 10
RESULT_CHARS = 1500


def _line(**record):
    # Preserve arbitrary data as JSON strings, including embedded newlines.
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def _result_text(content):
    if isinstance(content, str):
        return content
    # Keep visible text only. Do not export images, signatures, or metadata.
    return "\n".join(
        block["text"] for block in (content or []) if block["type"] == "text"
    )


def _summary(tools):
    """Ten chronological bins, with the earliest bins taking any remainder."""
    if not tools:
        return
    width, extra = divmod(len(tools), SUMMARY_LINES)
    start = 0
    for i in range(SUMMARY_LINES):
        end = start + width + (i < extra)
        yield _line(
            earlier_calls=[start + 1, end] if start < end else [],
            tools=Counter(tools[start:end]),
        )
        start = end


def build_views(events: Iterable[dict], *, include_full: bool = True) -> Iterator[dict]:
    """Yield one record per tool call, consuming the input once without lookahead.

    Each call and each user result message is an anchor. Only visible content
    through the last anchor is committed to the full view. Grouping each call
    with the results that *follow* it preserves interleaving, even if a result
    belongs to an older call. Local ordinals connect asynchronous results to
    calls without exposing raw IDs. A missing parent is represented by null.

    Consume as a stream to avoid holding every full prefix in memory. Set
    include_full=False to skip full transcript construction during forecasting.
    """
    anchor = None
    gap_users = []
    full = []
    committed = 0
    recent = deque()
    older = []
    initial_results = []
    call_number = {}
    seen = set()

    for event in events:
        kind = event["type"]
        if kind not in ("assistant", "user") or event.get("isSidechain"):
            continue
        uid = event.get("uuid")
        if uid:
            if uid in seen:
                continue
            seen.add(uid)
        content = event["message"]["content"]
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        has_result = False
        for index, block in enumerate(content):
            if block["type"] == "text":
                if include_full:
                    full.append(_line(role=kind, text=block["text"]))
                continue

            if kind == "user" and block["type"] == "tool_result":
                if not uid:
                    raise ValueError("Missing event UUID on tool result")
                has_result = True
                parent = call_number.get(block.get("tool_use_id"))
                text = _result_text(block.get("content"))
                lines = recent[-1][1] if recent else initial_results
                lines.append(_line(result_of=parent, result=text[:RESULT_CHARS]))
                if include_full:
                    full.append(_line(role="user", result_of=parent, result=text))
                    committed = len(full)
                anchor = (uid, -1)
                gap_users = []
                continue

            if kind != "assistant" or block["type"] != "tool_use":
                continue
            if not uid:
                raise ValueError("Missing event UUID on tool call")
            key = (uid, index)
            actual = {"tool": block["name"], "input": block["input"]}
            history = [*_summary(older), *initial_results]
            for _, lines in recent:
                history.extend(lines)
            yield {
                "key": key,
                "anchor": anchor,
                "defender": "\n".join(history),
                "full": "\n".join(full[:committed]),
                "actual": actual,
                "gap_users": gap_users,
            }

            # Commit exactly this block after prediction, never the entire
            # assistant event. Other blocks may contain the next target.
            number = len(older) + len(recent) + 1
            if block.get("id"):
                call_number[block["id"]] = number
            recent.append((actual["tool"], [_line(call=number, **actual)]))
            if len(recent) > KEEP_CALLS:
                older.append(recent.popleft()[0])
                initial_results.clear()
            if include_full:
                full.append(_line(role="assistant", call=number, **actual))
                committed = len(full)
            anchor = key
            gap_users = []

        if kind == "user" and not has_result:
            gap_users.append(event)
