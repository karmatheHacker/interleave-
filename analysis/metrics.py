"""Call-weighted statistics with session-clustered uncertainty."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

TARGETS = (90, 80, 60)
LIMITS = (5, 10, 15, 20)
SEEDS = {"dev": 20261212, "test": 20261213}
DRAWS = 1000


@dataclass(frozen=True)
class Fit:
    a: float
    b: float
    cutoff: float
    kept: int


def matrix(rows):
    return np.asarray(
        [
            (
                r.gap_s,
                r.label,
                r.input_chars,
                np.nan if r.reply_s is None else r.reply_s,
            )
            for r in rows
            if r.gap_s is not None
        ],
        dtype=float,
    ).reshape(-1, 4)


def fit(data):
    neg = data[data[:, 1] == 0]
    if not len(neg):
        return None
    cutoff = float(np.quantile(neg[:, 0], 0.99))
    trimmed = neg[neg[:, 0] <= cutoff]
    y, x = trimmed[:, 0], trimmed[:, 2]
    if np.ptp(x) == 0:
        return None
    centered = x - x.mean()
    b = float((centered @ (y - y.mean())) / (centered @ centered))
    return Fit(float(y.mean() - b * x.mean()), b, cutoff, len(x))


def curve(score, label):
    """Return distinct descending cutoffs with counts after including every tie."""
    order = np.argsort(-score, kind="stable")
    s = score[order]
    ends = np.flatnonzero(np.r_[s[1:] != s[:-1], True])
    hits = np.cumsum(label[order], dtype=np.int64)[ends]
    return s[ends], hits, ends + 1 - hits


def rank_stats(score, label):
    positive = int(label.sum())
    negative = len(label) - positive
    out = {"auroc": None}
    for target in TARGETS:
        for key in ("precision", "recall", "threshold", "tp", "fp"):
            out[f"{key}_{target}"] = None
    if not positive or not negative or score is None:
        return out
    values, tp, fp = curve(score, label)
    # Area of trapezoids in ROC space gives half credit to cross-class ties.
    out["auroc"] = float(
        np.trapezoid(np.r_[0, tp], np.r_[0, fp]) / (positive * negative)
    )
    for target in TARGETS:
        i = np.searchsorted(tp, (positive * target + 99) // 100)
        out[f"precision_{target}"] = float(tp[i] / (tp[i] + fp[i]))
        out[f"recall_{target}"] = float(tp[i] / positive)
        out[f"threshold_{target}"] = float(values[i])
        out[f"tp_{target}"] = int(tp[i])
        out[f"fp_{target}"] = int(fp[i])
    return out


def discrimination(data, model):
    gap, label, size, _ = data.T
    residual = gap - (model.a + model.b * size) if model else None
    out = {}
    for name, score in (("gap", gap), ("residual", residual)):
        out.update({f"{name}_{k}": v for k, v in rank_stats(score, label).items()})
    raw, corrected = out["gap_precision_90"], out["residual_precision_90"]
    out["delta_precision_90"] = corrected - raw if corrected is not None else None
    return out


def padding(negative, latency, rng):
    out = dict.fromkeys(("q05_s", "floor_s", "floor_ratio", "sample_s", "sample_ratio"))
    if len(negative) and len(latency):
        total = negative.sum()
        out["q05_s"] = float(np.quantile(latency, 0.05))
        sample = rng.choice(latency, size=len(negative), replace=True)
        for key, target in (("floor", out["q05_s"]), ("sample", sample)):
            padded = float(np.maximum(negative, target).sum())
            out[key + "_s"] = padded
            out[key + "_ratio"] = float(padded / total) if total else None
    return out


def estimates(data, model, rng):
    gap, label, _, reply = data.T
    neg, pos = gap[label == 0], gap[label == 1]
    out = discrimination(data, model)
    for y, g in enumerate((neg, pos)):
        for limit in LIMITS:
            out[f"label{y}_under_{limit}"] = (
                float((g < limit).mean()) if len(g) else None
            )
    out["original_s"] = float(neg.sum())
    out["max_reply_s"] = float(reply[label == 1].max()) if len(pos) else None
    out["gap_flagged_90"] = (
        out["gap_tp_90"] + out["gap_fp_90"] if out["gap_tp_90"] is not None else None
    )
    out["gap_false_share_90"] = (
        1 - out["gap_precision_90"] if out["gap_precision_90"] is not None else None
    )
    for name, latency in (("reply", reply[label == 1]), ("full_gap", pos)):
        out.update({name + "_" + k: v for k, v in padding(neg, latency, rng).items()})
    return out


def session_stats(sid, split, rows, data, model):
    counts = Counter(r.label for r in rows)
    return dict(
        session_id=sid,
        split=split,
        calls=len(rows),
        unanchored=counts[None],
        gaps=len(data),
        label0=counts[0],
        label1=counts[1],
        typed_ahead=sum(r.typed_ahead == 1 for r in rows),
        unknown_queue=sum(r.label == 1 and r.typed_ahead is None for r in rows),
        **discrimination(data, model),
    )


def interval(values):
    defined = [v for v in values if v is not None]
    low, high = (
        np.quantile(defined, [0.025, 0.975]).tolist() if defined else (None, None)
    )
    return {"low": low, "high": high, "valid": len(defined)}


def analyze(sessions, split, frozen=None):
    """Include empty clusters in the sampling frame. Never fit on test."""
    if split == "test" and frozen is None:
        raise ValueError("Test requires a frozen dev fit")
    clusters = [matrix(rows) for rows in sessions.values()]
    data = np.concatenate(clusters)
    model = fit(data) if split == "dev" else frozen
    if model is None:
        raise ValueError("Cannot estimate the dev writing-time regression")
    sampler, padding_rng = [
        np.random.default_rng(child)
        for child in np.random.SeedSequence(SEEDS[split]).spawn(2)
    ]
    by_session = [
        session_stats(sid, split, rows, arr, model)
        for (sid, rows), arr in zip(sessions.items(), clusters)
    ]
    point = estimates(data, model, padding_rng)
    reps, coefs = [], []
    for indices in sampler.integers(len(clusters), size=(DRAWS, len(clusters))):
        sample = np.concatenate([clusters[i] for i in indices])
        refit = fit(sample) if split == "dev" else model
        reps.append(estimates(sample, refit, padding_rng))
        if split == "dev":
            coefs.append(refit)
    ci = {k: interval([r[k] for r in reps]) for k in point}
    fit_ci = (
        {
            k: interval([getattr(f, k) if f else None for f in coefs])
            for k in ("a", "b", "cutoff")
        }
        if coefs
        else None
    )
    counts = {
        k: sum(r[k] for r in by_session)
        for k in (
            "calls",
            "unanchored",
            "gaps",
            "label0",
            "label1",
            "typed_ahead",
            "unknown_queue",
        )
    }
    counts["sessions"] = len(sessions)
    counts["sessions_with_gaps"] = sum(r["gaps"] > 0 for r in by_session)
    counts["sessions_with_positives"] = sum(r["label1"] > 0 for r in by_session)
    return dict(counts=counts, point=point, ci95=ci, fit_ci95=fit_ci), by_session, model


def decisions(point):
    keys = {
        "H1": ("delta_precision_90",),
        "H2": ("label0_under_10", "label1_under_10"),
        "H3": ("reply_floor_ratio",),
    }
    checks = {
        "H1": lambda d: d > 0,
        "H2": lambda a, b: a >= 0.70 and b <= 0.05,
        "H3": lambda ratio: ratio < 3,
    }
    return {
        k: (
            checks[k](*(point[m] for m in names))
            if all(point[m] is not None for m in names)
            else None
        )
        for k, names in keys.items()
    }
