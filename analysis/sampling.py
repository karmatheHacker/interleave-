"""Prospectively sample primary SWE-chat logs. Never expose text in derived records."""

from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import numpy as np

from cohort import never
from dev_windows import dev_ids, _sources
from source import MANIFEST
from traces import ordered_events, parse

DATASET = "SALT-NLP/SWE-chat"
REVISION = "202b071f18e03c79df5a7287565ce2ebc5ee7756"
TARGET = 250
CAP = 5
TASKS = {
    "fix": r"\b(fix|bug|error|broken|debug|crash)\w*\b",
    "feature": r"\b(add|build|implement|create|feature)\w*\b",
    "refactor": r"\b(refactor|cleanup|simplify|reorganize)\w*\b",
    "explore": r"\b(explain|find|inspect|explore|review|where|how)\w*\b",
}


def digest(text):
    return sha256(("20261212|" + text).encode()).hexdigest()


def candidates(meta, forbidden, audit):
    """Round-robin ordering is independent of event times, labels and outcomes."""
    projects = defaultdict(list)
    ids = set()
    for r in sorted(meta, key=lambda m: digest(str(m.get("session_id")))):
        sid = r.get("session_id")
        if any(r.get(k) in (None, "") for k in ("session_id", "repo_id", "user_id")):
            audit["missing_metadata"] += 1
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", sid):
            audit["unsupported_id"] += 1
            continue
        if sid in forbidden or not never(sid):
            audit["prior_exposure"] += 1
            continue
        if sid in ids:
            audit["duplicate"] += 1
            continue
        ids.add(sid)
        agent = str(r.get("agent_type") or r.get("agent") or r.get("agent_name") or "")
        if agent.lower().replace("-", " ").strip() != "claude code":
            audit["other_harness"] += 1
            continue
        projects[r["repo_id"]].append(r)
    return [
        row
        for _, _, row in sorted(
            (i, digest(str(repo)), row)
            for repo, group in projects.items()
            for i, row in enumerate(group)
        )
    ]


def first_task(event):
    from traces import EXCLUDED
    from cohort import exclusion

    if event.get("isMeta") or event.get("isCompactSummary"):
        return None
    content = event["message"]["content"]
    if isinstance(content, list):
        if any(b["type"] == "tool_result" for b in content):
            return None
        content = "".join(b["text"] for b in content if b["type"] == "text")
    if content.lstrip().startswith(EXCLUDED) or exclusion(event, content):
        return None
    return next(
        (name for name, pattern in TASKS.items() if re.search(pattern, content, re.I)),
        "unknown",
    )


def context(path, sid):
    """Parallel feature pass. Count every assistant event, even those without a call."""
    previous, prior_chars, compact = None, 0, False
    features = []
    models, versions = Counter(), Counter()
    task = None
    for t, event in ordered_events([path], sid, Counter()):
        compact |= bool(event.get("isCompactSummary"))
        if event["type"] == "queue-operation":
            continue
        version = re.match(r"^(\d+\.\d+)(?:\.|$)", str(event.get("version", "")))
        if version:
            versions[version[1]] += 1
        content = event["message"]["content"]
        blocks = content if isinstance(content, list) else []
        if event["type"] == "user":
            if task is None:
                task = first_task(event)
            if any(b["type"] == "tool_result" for b in blocks):
                prior_chars = len(
                    json.dumps(blocks, ensure_ascii=False, separators=(",", ":"))
                )
            continue
        model = str(event["message"].get("model", "")).lower()
        family = next((k for k in ("opus", "sonnet", "haiku") if k in model), "unknown")
        models[family] += 1
        for block in blocks:
            if block["type"] == "tool_use":
                features.append(
                    (
                        prior_chars,
                        (t - previous).total_seconds()
                        if previous is not None
                        else np.nan,
                        compact,
                    )
                )
                prior_chars = len(
                    json.dumps(
                        block["input"], ensure_ascii=False, separators=(",", ":")
                    )
                )
        previous = t
    return features, {
        "model": models.most_common(1)[0][0] if models else "unknown",
        "version": versions.most_common(1)[0][0] if versions else "unknown",
        "task": task or "unknown",
        "harness": "Claude Code",
        "scenario": "A",
    }


def derive(path, sid, i, split, meta=None):
    rows, audit = parse([path], sid, split)
    aux, group = context(path, sid)
    if meta:
        group.update(
            repo=digest(str(meta["repo_id"]))[:16],
            contributor=digest(str(meta["user_id"]))[:16],
        )
    out = []
    for row, (chars, delta, compact) in zip(rows, aux, strict=True):
        if row.gap_s is None:
            continue
        out.append(
            dict(
                sid=i,
                y=row.label,
                y2=row.label_v2,
                size=row.input_chars,
                gap=row.gap_s,
                end=datetime.fromisoformat(row.timestamp).timestamp(),
                reply=row.reply_s if row.reply_s is not None else np.nan,
                reply2=row.reply_v2_s if row.reply_v2_s is not None else np.nan,
                queue=-1 if row.typed_ahead is None else row.typed_ahead,
                prior_chars=chars,
                prev_assistant_s=delta,
                post_compaction=compact,
                call=row.call_index,
            )
        )
    group["length"] = (
        "short" if len(out) < 20 else ("medium" if len(out) < 100 else "long")
    )
    return out, group, audit


def frame(samples):
    flat = [r for rs, _, _ in samples for r in rs]
    if not flat:
        raise ValueError("No eligible anchored calls")
    return {k: np.asarray([r[k] for r in flat]) for k in flat[0]}


def dev_set():
    samples = [
        derive(p, sid, i, "dev")
        for i, (sid, p) in enumerate(_sources(dev_ids()).items())
    ]
    return frame(samples), [g for _, g, _ in samples]


def primary_path(row):
    """Both primary shards in the pinned release. Do not follow arbitrary pointers."""
    sid = row["session_id"]
    path = row["transcript_path"]
    if not path:
        return None
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", sid) or path not in {
        f"transcripts/{sid}.jsonl",
        f"transcripts1/{sid}.jsonl",
    }:
        raise ValueError("Unexpected primary pointer or mismatched session ID")
    return path


def _ordered_files(
    queue, get_path, target, samples, projects, contributors, audit, workers
):
    """Parallelize downloads only, consuming the registered order, even on slow files."""
    pending = deque()
    remaining = iter(queue)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while len(samples) < target:
            while len(pending) < min(workers, target - len(samples)):
                r = next(remaining, None)
                if r is None:
                    break
                if projects[r["repo_id"]] >= CAP or contributors[r["user_id"]] >= CAP:
                    audit["cap"] += 1
                    continue
                pending.append((r, pool.submit(get_path, r["session_id"])))
            if not pending:
                break
            r, future = pending.popleft()
            # Propagate access and transport failures. A slow or failed download
            # must never result in a different cohort.
            yield r, future.result()


def enroll(
    meta,
    forbidden,
    get_path,
    target=TARGET,
    *,
    workers=1,
    skip=0,
    prior=(),
    progress=None,
):
    audit, projects, contributors, diagnostics = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    queue = candidates(meta, forbidden, audit)
    if skip or prior:
        prefix = {r["session_id"] for r in queue[:skip]}
        old = {r["session_id"] for r in prior}
        if not old <= prefix or len(old) != len(prior) or not 0 < skip <= len(queue):
            raise ValueError("Invalid continuation prefix")
        projects.update(r["repo_id"] for r in prior)
        contributors.update(r["user_id"] for r in prior)
        queue = queue[skip:]
    samples, digests = [], []
    checked = 0
    for r, path in _ordered_files(
        queue, get_path, target, samples, projects, contributors, audit, workers
    ):
        repo, user = r["repo_id"], r["user_id"]
        if projects[repo] >= CAP or contributors[user] >= CAP:
            audit["cap"] += 1
            continue
        sid = r["session_id"]
        if path is None:
            audit["no_primary_transcript"] += 1
            continue
        checked += 1
        if progress is not None:
            progress["checked"] = checked
        try:
            result = derive(path, sid, len(samples), "test-fresh", r)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            reason = (
                "identity"
                if str(error).startswith("Multiple session IDs")
                else type(error).__name__
            )
            audit["parse_" + reason] += 1
            continue
        if not result[0]:
            a = result[2]
            if not a.get("calls") and a.get("untimed_assistant"):
                audit["untimed_assistant_without_timed_calls"] += 1
            else:
                audit["no_anchored_tool_calls"] += 1
            continue
        samples.append(result)
        if progress is not None:
            progress["eligible"] = len(samples)
        # Never export raw free text, including unknown event-type strings.
        diagnostics.update(
            {
                k: v
                for k, v in result[2].items()
                if k
                in {
                    "lines",
                    "calls",
                    "sidechain",
                    "repeated_uuid",
                    "no_anchor",
                    "timestamp_reversals",
                    "unknown_lag",
                    "notification_only_gaps",
                    "untimed_assistant",
                    "untimed_user",
                    "untimed_queue-operation",
                    "queue_enqueue",
                    "queue_dequeue",
                    "results",
                    "deliveries",
                    "deliveries_v2",
                }
            }
        )
        digests.append(sha256(path.read_bytes()).hexdigest())
        projects[repo] += 1
        contributors[user] += 1
        if workers > 1 and len(samples) % 25 == 0:
            print(f"Enrolled {len(samples)}/{target} in registered order", flush=True)
    if len(samples) != target:
        raise ValueError(
            f"Only {len(samples)} eligible sessions. No test-fresh estimate. {dict(audit)}"
        )
    receipt = dict(
        dataset=DATASET,
        revision=REVISION,
        eligible=len(samples),
        candidate_pool=len(queue),
        checked=checked,
        unvisited=len(queue) - checked - audit["cap"] - audit["no_primary_transcript"],
        maximum_per_project=max(projects.values()),
        maximum_per_contributor=max(contributors.values()),
        metadata=len(meta),
        projects=len(projects),
        contributors=len(contributors),
        exclusions=dict(audit),
        transcript_sha256=digests,
        diagnostics=dict(diagnostics),
    )
    if skip:
        receipt["skipped"] = skip
        receipt["prior_enrolled"] = len(prior)
        for key in (
            "projects",
            "contributors",
            "maximum_per_project",
            "maximum_per_contributor",
        ):
            receipt["cumulative_" + key] = receipt.pop(key)
    return frame(samples), [g for _, g, _ in samples], receipt


def collect():
    from huggingface_hub import hf_hub_download
    import polars as pl

    def fetch(name):
        return Path(
            hf_hub_download(DATASET, name, repo_type="dataset", revision=REVISION)
        )

    table = pl.scan_parquet(fetch("sessions.parquet"))
    fields = table.collect_schema().names()
    required = ["session_id", "repo_id", "user_id", "agent", "transcript_path"]
    if not set(required) <= set(fields):
        raise ValueError("SWE-chat metadata schema drift. Check IDs before enrolling.")
    meta = table.select(required).collect().to_dicts()
    pointers = {r["session_id"]: r for r in meta}
    if len(pointers) != len(meta):
        raise ValueError("Metadata contains duplicate session pointers")
    forbidden = {Path(n).stem for n in json.loads(MANIFEST.read_text())["sha256"]}

    def transcript(sid):
        name = primary_path(pointers[sid])
        return fetch(name) if name else None

    return enroll(meta, forbidden, transcript, workers=6)
