"""Audit the saved, aggregate SWE-chat result. Never read event data or refit."""

from hashlib import sha256
from math import isfinite
import re


def require(condition, message):
    if not condition:
        raise ValueError("Fresh evidence: " + message)


def validate(data):
    f = data.get("fresh")
    robust = data.get("robustness")
    if f is None:
        require(robust is None, "perturbations without cohort")
        return
    p, r, m = f["primary"], f["refined"], f["provenance"]
    require(
        m["revision"] == "202b071f18e03c79df5a7287565ce2ebc5ee7756"
        and m["dataset"] == "SALT-NLP/SWE-chat",
        "wrong dataset revision",
    )
    require(re.fullmatch("[a-f0-9]{40}", m["code_commit"]), "invalid code revision")
    n = m["eligible"]
    require(n == p["sessions"] == r["sessions"] == 250, "wrong enrollment size")
    hashes = m["transcript_sha256"]
    require(
        len(set(hashes)) == len(hashes) == n
        and all(re.fullmatch("[0-9a-f]{64}", x) for x in hashes),
        "duplicate or invalid hashes",
    )
    require(
        sha256("".join(hashes).encode()).hexdigest() == m["cohort"],
        "cohort digest mismatch",
    )
    require(
        p["gaps"]
        == r["gaps"]
        == m["diagnostics"]["calls"] - m["diagnostics"]["no_anchor"],
        "gap counts do not reconcile",
    )
    require(
        p["positives"] >= r["positives"]
        and m["positives_unknown_lag"] + m["positives_typed_ahead"] <= p["positives"],
        "inconsistent label counts",
    )
    require(
        m["metadata"] == n + m["unvisited"] + sum(m["exclusions"].values()),
        "unreconciled exclusions",
    )
    require(
        m["candidate_pool"]
        == m["checked"]
        + m["unvisited"]
        + m["exclusions"].get("cap", 0)
        + m["exclusions"].get("no_primary_transcript", 0),
        "unreconciled candidate pool",
    )
    for key, total, maximum in (
        ("repo", "projects", "maximum_per_project"),
        ("contributor", "contributors", "maximum_per_contributor"),
    ):
        groups = [v for name, v in f["strata"].items() if name.startswith(key + "/")]
        require(
            len(groups) == m[total]
            and sum(g["sessions"] for g in groups) == n
            and max(g["sessions"] for g in groups) == m[maximum] <= 5,
            "invalid " + key + " cap",
        )
    for key in (
        "repo",
        "contributor",
        "harness",
        "scenario",
        "model",
        "length",
        "version",
        "task",
        "density",
    ):
        groups = [v for name, v in f["strata"].items() if name.startswith(key + "/")]
        for count in ("sessions", "positives", "gaps"):
            require(
                sum(g[count] for g in groups) == p[count], "stratum totals for " + key
            )
    require(
        robust is not None,
        "perturbations incomplete, keep the saved evaluation receipt",
    )
    cells = robust["cells"]
    require(
        len({c["scenario"] for c in cells}) == len(cells) == 41,
        "partial perturbation grid",
    )
    base = next(c for c in cells if c["family"] == "baseline")
    require(
        all(p["point"][k] == x for k, x in base["point"].items()),
        "perturbation baseline mismatch",
    )
    for group in (p, r):
        point = group["point"]
        if point["delta_precision_90"] is not None:
            delta = point["residual_precision_90"] - point["gap_precision_90"]
            require(
                abs(delta - point["delta_precision_90"]) < 1e-12, "paired gain mismatch"
            )
        if point["reply_floor_ratio"] is not None:
            require(
                abs(
                    point["reply_floor_s"] / point["original_s"]
                    - point["reply_floor_ratio"]
                )
                < 1e-12,
                "wrong floor cost denominator",
            )

    def walk(o):
        if isinstance(o, list):
            for v in o:
                walk(v)
        if not isinstance(o, dict):
            return
        if "point" in o:
            require(o["point"].keys() == o["ci95"].keys(), "missing intervals")
            for k, v in o["point"].items():
                if v is None:
                    continue
                support = o["hour_support"] if k == "rho_hour" else o
                require(
                    support["sessions"] >= 30
                    and 50 <= support["positives"] < support["gaps"]
                    and support["status"] == "ok",
                    "unsupported estimate " + k,
                )
                ci = o["ci95"][k]
                require(
                    ci["valid"] == 1000
                    and all(isfinite(t) for t in (v, ci["low"], ci["high"]))
                    and ci["low"] <= ci["high"],
                    "incomplete interval for " + k,
                )
        for v in o.values():
            walk(v)

    walk([f, robust])
