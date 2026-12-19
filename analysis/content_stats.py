"""Trace Commons message-content comparison, conditional on saved judgments."""

from math import isfinite
from numbers import Integral

import numpy as np

from evidence import DRAWS, ranks, ratio, record, weights

SEED = 20261215
GROUPS = {
    "all": "All",
    "yes": "Typed ahead",
    "no": "Known, not ahead",
    "unknown": "Unknown lag",
}


def _check(score):
    if (
        isinstance(score, bool)
        or not isinstance(score, Integral)
        or not 0 <= score <= 6
    ):
        raise ValueError("Expected three verdicts summed in integer half-points")


def classify(a, c):
    """Represent each probability exactly as an integer numerator over six."""
    _check(a)
    _check(c)
    if a >= 4 and c <= 2:
        return "steering"
    if a >= 4 and c >= 4:
        return "go-ahead only"
    return "unclear"


def analyze(rows):
    """Use the same draws of complete sessions across all lag subsets."""
    rows = list(rows)
    for r in rows:
        if not isinstance(r["session"], str) or not r["session"]:
            raise ValueError("Missing session identifier")
        if r["lag"] not in ("yes", "no", "unknown"):
            raise ValueError("Missing or invalid lag category")
        if not isfinite(r["residual"]):
            raise ValueError("Nonfinite timing residual")
        if r["control"] is not None:
            _check(r["control"])
    labels = np.array([classify(r["a"], r["c"]) for r in rows], dtype=str)
    lag = np.array([r["lag"] for r in rows], dtype=str)
    residual = np.array([r["residual"] for r in rows], dtype=float)
    sessions, ids = np.unique([r["session"] for r in rows], return_inverse=True)
    w = weights(len(sessions), SEED) if rows else np.zeros((DRAWS + 1, 0), dtype=int)
    resolved = np.array([r["a"] >= 4 for r in rows], dtype=bool)
    flags = {
        "gaps": np.ones(len(rows), dtype=bool),
        "controls": np.array([r["control"] is not None for r in rows], dtype=bool),
        "resolved": resolved,
        "steering": labels == "steering",
        "go_ahead": labels == "go-ahead only",
        "middle": resolved & (labels == "unclear"),
        "unclear": labels == "unclear",
    }
    groups = {}
    for key in GROUPS:
        keep = flags["gaps"] if key == "all" else lag == key
        totals = {
            name: w @ np.bincount(ids[keep & flag], minlength=len(sessions))
            for name, flag in flags.items()
        }
        counts = {name: int(values[0]) for name, values in totals.items()}
        counts["sessions"] = int(len(np.unique(ids[keep])))
        table = dict(
            counts=counts, status="ok" if counts["gaps"] else "empty", point={}, ci95={}
        )
        for metric in ("resolved", "steering", "go_ahead", "middle", "unclear"):
            base = "gaps" if metric in ("resolved", "unclear") else "resolved"
            record(table, metric, ratio(totals[metric], totals[base]))
        # AUC is defined only when both clear classes occur. No threshold fitting.
        auc = None
        if counts["steering"] and counts["go_ahead"]:
            chosen = keep & (flags["steering"] | flags["go_ahead"])
            auc = ranks(ids[chosen], flags["steering"][chosen], residual[chosen], w)[
                "auroc"
            ]
        record(table, "auroc", auc)
        groups[key] = table
    return dict(seed=SEED, draws=DRAWS, groups=groups)


def _cell(group, metric):
    value, ci = group["point"][metric], group["ci95"][metric]
    if value is None:
        return "NA (0 valid)"
    fmt = ".3f" if metric == "auroc" else ".1%"
    estimate = format(value, fmt)
    if metric != "auroc":
        counts = group["counts"]
        base = "gaps" if metric in ("resolved", "unclear") else "resolved"
        estimate = f"{counts[metric]}/{counts[base]} · {estimate}"
    bounds = "NA" if not ci["valid"] else f"[{ci['low']:{fmt}}, {ci['high']:{fmt}}]"
    return f"{estimate} {bounds} ({ci['valid']:,} valid)"


def markdown(results):
    groups = [results["groups"][key] for key in GROUPS]
    lines = [
        "### Does message content improve the forecast?",
        "",
        "A includes the real message. C replaces it with “continue”. Resolved means "
        "p_A ≥ 2/3. Within resolved gaps, steering means p_C ≤ 1/3 and go-ahead only "
        "means p_C ≥ 2/3. The remaining resolved gaps have p_C = 1/2. Unclear includes "
        "these middle cases and all unresolved gaps.",
        "",
        "| Measure | " + " | ".join(GROUPS.values()) + " |",
        "|---|---:|---:|---:|---:|",
        "| Sessions / gaps / matched controls | "
        + " | ".join(
            " / ".join(
                str(g["counts"][key]) for key in ("sessions", "gaps", "controls")
            )
            for g in groups
        )
        + " |",
    ]
    for name, metric in (
        ("Resolved / all", "resolved"),
        ("Steering / resolved", "steering"),
        ("Go-ahead only / resolved", "go_ahead"),
        ("Middle / resolved", "middle"),
        ("Unclear / all", "unclear"),
        ("Residual AUROC", "auroc"),
    ):
        lines.append(
            f"| {name} | " + " | ".join(_cell(g, metric) for g in groups) + " |"
        )
    lines += [
        "",
        "AUROC compares steering with go-ahead only. Higher timing residuals predict "
        "steering. Ties receive half credit. Missing classes or denominators give NA.",
        "",
        f"Brackets show 95% percentile intervals across {results['draws']:,} draws of "
        "whole sessions. Each cell counts defined draws. We apply the same draws to "
        "each queue group. A session can contribute to multiple groups. Intervals "
        "condition on the sampled forecasts and judgments. These small samples describe "
        "the proxy model’s forecasts and cannot establish a message’s causal effect.",
    ]
    return "\n".join(lines) + "\n"
