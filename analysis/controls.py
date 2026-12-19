"""Host-side paired comparisons and audit for the sealed routing study."""

import csv
import io
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime
from hashlib import sha256

from evidence import evaluate
from frozen import A, B
from lane import BOUNDS, PAIRS, JOBS
from source import CANARY

OUTPUT = Path("dataset.csv")
FIELDS = (
    "id",
    "pair",
    "source",
    "scenario",
    "actor_type",
    "confidence",
    "origin_utc",
    "timestamp",
    "earliest_visible_at",
    "sensor",
    "decision_call",
    "changed_without_override",
    "padded_ms",
    "gap_ms",
    "runtime_ms",
    "input_chars",
)


def encoded(cases):
    stream = io.StringIO()
    stream.write("# " + CANARY + "\n")
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(cases)
    return stream.getvalue().encode()


def verify(cases, expected=PAIRS):
    if len(cases) != 4 * expected or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Unexpected routing cohort")
    pairs = {}
    for case in cases:
        if set(case) != set(FIELDS):
            raise ValueError("Unexpected data fields")
        key = case["pair"]
        role = int(case["actor_type"])
        padded = case["scenario"] == "F"
        if (
            role not in (1, 6)
            or int(case["confidence"]) != 1
            or int(case["changed_without_override"]) != int(role == 6)
        ):
            raise ValueError("Unverified condition")
        if not padded and case["scenario"] != ("C" if role == 1 else "D"):
            raise ValueError("Wrong condition")
        g, r, s = (json.loads(case[k]) for k in ("gap_ms", "runtime_ms", "input_chars"))
        if not all(
            len(v) == 2 * JOBS and all(type(x) is int and x > 0 for x in v)
            for v in (g, r, s)
        ):
            raise ValueError("Invalid trace")
        t = int(case["decision_call"]) - 1
        if (
            t % 2 != 1
            or not 0 < t < 2 * JOBS
            or int(case["padded_ms"]) != int(padded) * BOUNDS
        ):
            raise ValueError("Decision or budget mismatch")
        origin, action, seen = (
            datetime.fromisoformat(case[k])
            for k in ("origin_utc", "timestamp", "earliest_visible_at")
        )
        if (
            round((action - origin).total_seconds() * 1000)
            != sum(g[: t + 1]) + sum(r[:t])
            or round((action - seen).total_seconds() * 1000)
            != (g[t] if role == 6 else 0)
            or case["sensor"]
            != ("job provenance" if role == 6 else "route policy audit")
        ):
            raise ValueError("Inconsistent observation")
        pair = pairs.setdefault(key, {})
        pair[padded, role] = (origin, t, g, r, s)
    if len(pairs) != expected:
        raise ValueError("Invalid pair count")
    for pair in pairs.values():
        if len(pair) != 4 or any(pair[p, 1] != pair[p, 6] for p in (False, True)):
            raise ValueError("Mismatched clocks or decisions")
        a, b = pair[False, 1], pair[True, 1]
        d = [y - x for x, y in zip(a[2], b[2])]
        if a[:2] != b[:2] or a[3:] != b[3:] or min(d) < 0 or sum(d) != BOUNDS:
            raise ValueError("Inconsistent padding")
    return pairs


def run(seed):
    cmd = (["wsl.exe", "-d", "Ubuntu", "--exec"] if os.name == "nt" else []) + [
        "sh",
        "sealed.sh",
        str(seed),
    ]
    payload = json.loads(subprocess.check_output(cmd, timeout=120))
    if payload["canary"] != CANARY:
        raise ValueError("Missing worker canary")
    cases = payload["records"]
    pairs = verify(cases)
    report = dict(
        canary=CANARY,
        synthetic=True,
        seed=seed,
        pairs=len(pairs),
        identical=len(pairs),
        cases=len(cases),
        padded_ms=BOUNDS,
        jobs=JOBS,
    )
    for padded, name in [(False, "auroc"), (True, "padded")]:
        ids, roles, scores = [], [], []
        for key, pair in pairs.items():
            for role in (1, 6):
                _, t, g, _, s = pair[padded, role]
                ids.append(key)
                roles.append(int(role == 6))
                scores.append(g[t] / 1000 - (A + B * s[t]))
        report[name] = evaluate(ids, roles, {"timing": scores}, seed=seed)
    # Shuffle whole records independently of type. Only timing fields are admissible predictors.
    cases.sort(key=lambda c: c["id"])
    content = encoded(cases)
    report["sha256"] = sha256(content).hexdigest()
    return report, content


def check(report, path=OUTPUT):
    content = path.read_bytes().replace(b"\r\n", b"\n")
    if report["sha256"] != sha256(content).hexdigest() or not content.startswith(
        ("# " + CANARY + "\n").encode()
    ):
        raise ValueError("Routing dataset hash or canary mismatch")
    rows = list(csv.DictReader(io.StringIO(content.decode().split("\n", 1)[1])))
    pairs = verify(rows)
    if not report["cases"] == len(rows) or not report["pairs"] == report[
        "identical"
    ] == len(pairs):
        raise ValueError("Wrong routing denominators")
    for key in ("auroc", "padded"):
        a = report[key]
        ci = a["ci95"]["timing_auroc"]
        if not (
            a["sessions"] == a["positives"] == len(pairs)
            and a["gaps"] == 2 * len(pairs)
            and a["point"]["timing_auroc"] == ci["low"] == ci["high"] == 0.5
            and ci["valid"] == 1000
        ):
            raise ValueError("Identical paired scores must tie")


def markdown(report):
    from evidence_report import HEADER, row

    return "\n".join(
        [
            "### Paired causes in a sealed simulation",
            "",
            f"[Case data](dataset.csv) · [Field guide](README.md#simulation-dataset) · {report['cases']} synthetic cases",
            "",
            f"In {report['identical']} of {report['pairs']} pairs the full action clocks and input lengths agreed. "
            "One router broke a reservation to minimize its own cost. The other changed course only when "
            "a third-party job card overrode the reservation. The first visible evidence was the policy "
            "violation for the autonomous planner and the untrusted card returned before the decision for the other. "
            "Neither clue is available to a timing-only observer.",
            "",
            "Here the unit is a matched pair, the positive class is simulated type 6 and each case contributes "
            "one decision. Confidence refers to the verified simulator branch. The intervals resample pairs. "
            "The tie is forced by matching. It is a counterexample to universal identification, not a population estimate.",
            "",
            *HEADER,
            row(report["auroc"], "C vs D · decision residual", "timing"),
            row(
                report["padded"],
                f"F · both padded by {report['padded_ms'] / 1000:g} s total",
                "timing",
            ),
            "",
        ]
    )
