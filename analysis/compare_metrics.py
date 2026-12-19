"""Dev-only comparison of replay variants on a fixed set of sampled calls."""

from collections import Counter

import numpy as np

from cohort import never
from metrics import interval
from replay_metrics import evaluate, predict


def _distribution(values, discrete):
    values = sorted(map(float, values))
    counts = Counter(values)
    q25, median, q75 = (
        np.quantile(values, [0.25, 0.5, 0.75]).tolist()
        if values
        else (None, None, None)
    )
    out = dict(
        n=len(values),
        q25=q25,
        median=median,
        q75=q75,
        tied_rows=sum(c for c in counts.values() if c > 1),
        tied_pairs=sum(c * (c - 1) // 2 for c in counts.values()),
    )
    if discrete:
        out["frequencies"] = [[x, count] for x, count in counts.items()]
    else:
        out["values"] = values
    return out


def _evaluate(rows, sessions, label, variant, draws, seed):
    sample = [
        dict(
            session_id=r["session_id"],
            y=r[label],
            residual=r["residual"],
            surprise=r[variant],
        )
        for r in rows
    ]
    # Each variant draws the same indices for a given frame. The dev fit is
    # repeated within each draw, while the original timing residual stays fixed.
    result = evaluate(sample, sample, sessions=sessions, draws=draws, seed=seed)
    scores = {k: [r[k] for r in sample] for k in ("residual", "surprise")}
    if result["logistic"] is not None:
        scores["combined"] = predict(result["logistic"], sample)
    result["distributions"] = {}
    result["cross_label_ties"] = {}
    for key, values in scores.items():
        by_label = {
            str(y): [v for v, r in zip(values, sample) if r["y"] == y] for y in (0, 1)
        }
        result["distributions"][key] = {
            y: _distribution(vals, key == "surprise") for y, vals in by_label.items()
        }
        negatives = Counter(by_label["0"])
        result["cross_label_ties"][key] = sum(negatives[v] for v in by_label["1"])
    return result


def _sensitivity(calls, sessions, variant, threshold, draws, seed):
    """Resample typed-positive sessions with the full-dev cutoff held fixed."""
    hits = sensitivity = None
    samples = []
    if calls and threshold is not None:
        totals = Counter(r["session_id"] for r in calls)
        flagged = Counter(r["session_id"] for r in calls if r[variant] >= threshold)
        hits = sum(flagged.values())
        sensitivity = hits / len(calls)
        counts = np.array([[flagged[s], totals[s]] for s in sessions])
        n = len(sessions)
        idx = np.random.default_rng(seed).integers(n, size=(draws, n))
        numerator, denominator = counts[idx].sum(axis=1).T
        samples = (numerator / denominator).tolist()
    return dict(
        threshold=threshold, hits=hits, sensitivity=sensitivity, ci95=interval(samples)
    )


def compare(rows, sessions, variants, draws=1000, seed=20261214):
    """Use only the supplied dev rows. Session lists include empty clusters."""
    out = {}
    for scope, ids in (("all", sessions), ("never", [s for s in sessions if never(s)])):
        subset = rows if scope == "all" else [r for r in rows if r["session_id"] in ids]
        out[scope] = {
            label: {v: _evaluate(subset, ids, label, v, draws, seed) for v in variants}
            for label in ("label_v2", "label")
        }

    typed = [r for r in rows if r["label_v2"] == 1 and r["typed_ahead_v2"] == 1]
    represented = {r["session_id"] for r in typed}
    ids = [s for s in sessions if s in represented]
    controls = [
        r for r in rows if r["session_id"] in represented and r["label_v2"] == 0
    ]
    # Never compute AUROC on the positive-only slice. The second analysis
    # adds each sampled negative from the same sessions exactly once.
    out["typed_ahead"] = {
        "n": len(typed),
        "sessions": len(ids),
        "negatives": len(controls),
        "calls": [
            dict(
                session_id=r["session_id"],
                call_index=int(r["call_index"]),
                **{v: float(r[v]) for v in variants},
            )
            for r in typed
        ],
        "variants": {},
        "comparison": {},
    }
    for v in variants:
        threshold = out["all"]["label_v2"][v]["point"]["surprise_threshold_90"]
        out["typed_ahead"]["variants"][v] = _sensitivity(
            typed, ids, v, threshold, draws, seed
        )
        out["typed_ahead"]["comparison"][v] = _evaluate(
            typed + controls, ids, "label_v2", v, draws, seed
        )
    return out
