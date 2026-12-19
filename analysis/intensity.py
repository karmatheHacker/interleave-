"""Session delivery density under the registered dev-only timing cutoff."""

import numpy as np

from evidence import ratio, record, support, weights
from frozen import A, B, BIN, CUTOFF

BINS = ("none", "loose", "close")
PREFIXES = (10, 25, 50, 100)


def _bins(density):
    return np.where(density == 0, 0, np.where(density < BIN, 1, 2))


def _centered_ranks(values, w):
    """Average ranks with ties and repeated sessions recomputed in every draw."""
    _, group = np.unique(values, return_inverse=True)
    order = np.argsort(group, kind="stable")
    starts = np.r_[0, 1 + np.flatnonzero(np.diff(group[order]))]
    mass = np.add.reduceat(w[:, order], starts, axis=1)
    mid = mass.cumsum(axis=1) - 0.5 * mass
    return mid[:, group] - 0.5 * w.sum(axis=1, keepdims=True)


def _spearman(x, y, w):
    a, b = _centered_ranks(x, w), _centered_ranks(y, w)

    def dot(u, v):
        return np.einsum("ij,ij,ij->i", w, u, v)

    return ratio(dot(a, b), np.sqrt(dot(a, a) * dot(b, b)))


def _confusion(table, logged, detected, w):
    """Rows are logged bins. Fractions use the total number of sessions."""
    table["bins"] = list(BINS)
    table["confusion_counts"] = None
    counts = f1 = None
    if w is not None:
        indicators = np.eye(9, dtype=np.int32)[3 * logged + detected]
        counts = (w @ indicators).reshape(-1, 3, 3)
        table["confusion_counts"] = counts[0].tolist()
        tp = counts.diagonal(axis1=1, axis2=2)
        # Require all three F1 denominators, including in each resample.
        f1 = ratio(2 * tp, counts.sum(axis=1) + counts.sum(axis=2)).mean(axis=1)
    record(table, "macro_f1", f1)
    for i, truth in enumerate(BINS):
        for j, prediction in enumerate(BINS):
            share = None if counts is None else counts[:, i, j] / table["sessions"]
            record(table, f"cm_{truth}_{prediction}", share)


def _stability(group, length, y, detected, final, seed):
    """Only sessions reaching k calls enter a prefix. Gate on those k labels."""
    order = np.argsort(group, kind="stable")
    position = np.empty_like(group)
    position[order] = np.arange(len(group)) - np.repeat(
        length.cumsum() - length, length
    )
    results = {}
    for k in PREFIXES:
        eligible = length >= k
        keep = eligible[group] & (position < k)
        table = support(group[keep], y[keep])
        agreement = mean_detections = None
        if table["status"] == "ok":
            hits = np.bincount(group[keep], detected[keep], minlength=len(length))[
                eligible
            ]
            match = _bins(100 * hits / k) == final[eligible]
            n = table["sessions"]
            w = weights(n, seed)
            agreement = (w @ match) / n
            mean_detections = (w @ hits) / n
        record(table, "agreement", agreement)
        record(table, "mean_detections", mean_detections)
        results[str(k)] = table
    return results


def analyze(data, seed):
    """Compare logged and detected positive gaps, weighting sessions equally."""
    sid, y, gap, size = (np.asarray(data[k]) for k in ("sid", "y", "gap", "size"))
    if sid.ndim != 1 or any(a.shape != sid.shape for a in (y, gap, size)):
        raise ValueError("Expected parallel vectors of anchored calls")
    if not np.isin(y, [0, 1]).all() or any(
        not np.isfinite(a).all() or (a < 0).any() for a in (gap, size)
    ):
        raise ValueError("Invalid label, duration or input length")

    table = support(sid, y)
    group = np.unique(sid, return_inverse=True)[1]
    length = np.bincount(group)
    detected = gap - (A + B * size) >= CUTOFF
    logged_hits = np.bincount(group, y)
    detected_hits = np.bincount(group, detected)
    logged = 100 * logged_hits / length
    predicted = 100 * detected_hits / length
    w = weights(len(length), seed) if table["status"] == "ok" else None
    record(table, "rho", _spearman(logged, predicted, w) if w is not None else None)
    final = _bins(predicted)
    _confusion(table, _bins(logged), final, w)

    # Zero-active-time sessions have defined per-call rates only.
    seconds = np.bincount(group, np.minimum(gap, 300))
    valid = seconds > 0
    keep = valid[group]
    hourly = support(sid[keep], y[keep])
    table["hour_support"] = {
        k: hourly[k] for k in ("sessions", "positives", "gaps", "status")
    }
    rho_hour = None
    if hourly["status"] == "ok":
        hourly_w = weights(hourly["sessions"], seed)
        rho_hour = _spearman(
            3600 * logged_hits[valid] / seconds[valid],
            3600 * detected_hits[valid] / seconds[valid],
            hourly_w,
        )
    record(table, "rho_hour", rho_hour)
    table["stability"] = _stability(group, length, y, detected, final, seed)
    return table
