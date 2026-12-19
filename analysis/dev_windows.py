"""Reconstruct the frozen V1 dev cohort and native three-call outcomes.

No split discovery or resampling. Only the replay dev artifacts and their
specific pinned raw sessions are needed. History and outcomes are unredacted
in memory here. The inference layer is responsible for redaction.
"""

from __future__ import annotations

import csv
from hashlib import sha256
import io
import json
from pathlib import Path

from cohort import flags
from replay_sample import aligned
from source import CANARY, DATASET, MANIFEST, RAW, REVISION, snapshot_download
from surprise import compact
from traces import parse, records
from views import build_views


# Freeze identities, order and V1 measurements from defdc8b. Normalize CRLF
# so the same checked-in CSV is accepted on Windows and Unix.
ID_DIGEST = "4116c80dc46a73fde641c1737fcd2114858efd46844739a8c3286e99f371e020"
CSV_DIGEST = "8d5d524037801a3225a7a2e6348e522fa436f270baa1aaf214f7ed2996770b51"


def dev_ids() -> list[str]:
    """The complete dev bootstrap frame, including unsampled sessions."""
    report = json.loads(Path("replay_dev.json").read_text(encoding="utf8"))
    ids = list(report["eligibility"])
    if (
        report["split"] != "dev"
        or sha256("\n".join(ids).encode()).hexdigest() != ID_DIGEST
    ):
        raise ValueError("Expected the original ordered V1 dev IDs")
    return ids


def _frozen_rows(ids):
    csv_text = Path("replay_dev.csv").read_text(encoding="utf8")
    if sha256(csv_text.encode()).hexdigest() != CSV_DIGEST:
        raise ValueError("The V1 dev CSV differs from defdc8b")
    stream = io.StringIO(csv_text)
    if stream.readline().strip() != "# " + CANARY:
        raise ValueError("Missing V1 canary")
    rows = []
    for record in csv.DictReader(stream):
        sid = record["session_id"]
        if sid not in ids:
            raise ValueError("Non-dev session in replay sample")
        rows.append(
            dict(
                session_id=sid,
                call_index=int(record["call_index"]),
                label_v2=int(record["label_v2"]),
                label=int(record["label"]),
                typed_ahead_v2=int(record["typed_ahead_v2"])
                if record["typed_ahead_v2"]
                else None,
                piloted=int(record["piloted"]),
                partially_read=int(record["partially_read"]),
                residual=float(record["residual"]),
                v1=float(record["surprise"]),
            )
        )
    return rows


def _sources(ids):
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    if manifest["dataset"] != DATASET or manifest["revision"] != REVISION:
        raise ValueError("Expected the pinned Trace Commons manifest")
    names = {sid: f"sessions/claude_code/{sid}.jsonl" for sid in ids}
    missing = [name for name in names.values() if not (RAW / name).is_file()]
    if missing:
        snapshot_download(
            repo_id=DATASET,
            repo_type="dataset",
            revision=REVISION,
            allow_patterns=missing,
            local_dir=RAW,
            token=False,
            max_workers=4,
        )
    paths = {}
    for sid, name in names.items():
        path = RAW / name
        if sha256(path.read_bytes()).hexdigest() != manifest["sha256"][name]:
            raise ValueError(f"Source mismatch on dev session {sid}")
        paths[sid] = path
    return paths


def _session_windows(path, sid, selected):
    """Join by event UUID and block index, never by native vs timing position."""
    # Reuse the V1 eligibility checks and the exact original prefix. Rebuild
    # the key map separately so aligned() retains its existing return contract.
    eligible, _ = aligned([path], sid)
    boundaries = {}
    parse([path], sid, "dev", boundaries=boundaries)
    by_index = {row.call_index: key for key, (_, row) in boundaries.items()}

    # Every native call can be an outcome, even an ineligible forecast target.
    # Capture all calls for this one session before slicing short final windows.
    actions = []
    positions = {}
    native = (event for _, event in records(path))
    for view in build_views(native, include_full=False):
        actual = view["actual"]
        positions[view["key"]] = len(actions)
        actions.append(
            {"tool": actual["tool"], "input": compact(actual["input"])[:300]}
        )
    if set(positions) != set(boundaries):
        raise RuntimeError("Native and timing call keys differ")

    for item in selected:
        index = item["call_index"]
        if index not in eligible:
            raise RuntimeError(
                f"Frozen target no longer eligible at {sid} call {index}"
            )
        row, history, _ = eligible[index]
        if any(
            item[k] != getattr(row, k) for k in ("label", "label_v2", "typed_ahead_v2")
        ) or any(item[k] != value for k, value in flags(sid).items()):
            raise RuntimeError(f"Frozen target metadata mismatch at {sid} call {index}")
        start = positions[by_index[index]]
        item.update(
            history=history, window=[a.copy() for a in actions[start : start + 3]]
        )


def build_batch() -> list[dict]:
    """Return the 195 scored V1 cases in frozen CSV order, with no new sampling."""
    ids = dev_ids()
    rows = _frozen_rows(ids)
    for sid, path in _sources(ids).items():
        selected = [r for r in rows if r["session_id"] == sid]
        if selected:
            _session_windows(path, sid, selected)
    return rows
