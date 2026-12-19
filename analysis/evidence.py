"""Paired whole-session bootstrap, including ties and unsupported groups."""

import numpy as np

DRAWS = 1000
RECALL = (90, 80, 60)
MIN_SESSIONS = 30
MIN_POSITIVES = 50


def support(sid, y):
    n, p = len(np.unique(sid)), int(np.sum(y))
    ok = n >= MIN_SESSIONS and MIN_POSITIVES <= p < len(y)
    return dict(
        sessions=n,
        positives=p,
        gaps=len(y),
        status="ok" if ok else "insufficient support",
        point={},
        ci95={},
    )


def record(table, key, values=None):
    """First element is the observed sample. Thereafter one value per draw."""
    point = None
    samples = []
    if values is not None and table["status"] == "ok":
        v = np.asarray(values, float)
        if len(v) != DRAWS + 1:
            raise ValueError("Expected point plus 1000 resamples")
        if np.isfinite(v[0]):
            point = float(v[0])
            samples = v[1:][np.isfinite(v[1:])]
    lo, hi = (
        np.quantile(samples, [0.025, 0.975]).tolist() if len(samples) else (None, None)
    )
    table["point"][key] = point
    table["ci95"][key] = dict(low=lo, high=hi, valid=len(samples))


def weights(n, seed):
    # For a session selected k times, include every one of its gaps k times.
    draws = np.random.default_rng(seed).integers(n, size=(DRAWS, n))
    reps = np.zeros((DRAWS + 1, n), np.int32)
    reps[0] = 1
    np.add.at(reps[1:], (np.arange(DRAWS)[:, None], draws), 1)
    return reps


def ratio(num, den):
    return np.divide(num, den, out=np.full(np.shape(num), np.nan), where=den > 0)


def ranks(groups, y, score, reps):
    # Only positive scores can be the highest inclusive recall threshold.
    # Cumulative weights at both edges of each positive tie give midrank AUC.
    pos = y == 1
    order = np.argsort(-score[pos], kind="stable")
    yes = groups[pos][order]
    thresholds = -score[pos][order]
    neg = np.argsort(-score[~pos], kind="stable")
    no = groups[~pos][neg]
    values = -score[~pos][neg]
    left, right = (
        np.searchsorted(values, thresholds, side=s) for s in ("left", "right")
    )
    last = np.searchsorted(thresholds, thresholds, side="right") - 1
    out = np.empty((4, len(reps)))
    block = max(1, min(len(reps), 1_000_000 // len(groups)))
    for i in range(0, len(reps), block):
        r = reps[i : i + block]
        wp = r[:, yes]
        p = np.cumsum(wp, axis=1, dtype=np.int32)
        n = np.empty((len(r), len(no) + 1), np.int32)
        n[:, 0] = 0
        np.cumsum(r[:, no], axis=1, dtype=np.int32, out=n[:, 1:])
        np_, nn = p[:, -1].astype(float), n[:, -1].astype(float)
        valid = (np_ > 0) & (nn > 0)
        less = nn[:, None] - 0.5 * (n[:, left] + n[:, right])
        out[0, i : i + len(r)] = ratio(np.einsum("ij,ij->i", wp, less), np_ * nn)
        row = np.arange(len(r))
        for k, target in enumerate(RECALL, 1):
            j = last[np.argmax(p >= ((np_ * target + 99) // 100)[:, None], axis=1)]
            tp, fp = p[row, j], n[row, right[j]]
            out[k, i : i + len(r)] = np.where(valid, ratio(tp, tp + fp), np.nan)
    return dict(zip(("auroc", "precision_90", "precision_80", "precision_60"), out))


def evaluate(sid, y, scores, *, seed, cost=None):
    sid, y = np.asarray(sid), np.asarray(y)
    if sid.ndim != 1 or y.shape != sid.shape or not np.isin(y, [0, 1]).all():
        raise ValueError("Invalid session or label vector")
    table = support(sid, y)
    ok = table["status"] == "ok"
    g = np.unique(sid, return_inverse=True)[1]
    w = weights(table["sessions"], seed) if ok else None
    paired = {}
    for name, s in scores.items():
        s = np.asarray(s, float)
        if s.shape != y.shape or not np.isfinite(s).all():
            raise ValueError("Invalid scores")
        vals = ranks(g, y, s, w) if ok else {}
        for key in ("auroc", "precision_90", "precision_80", "precision_60"):
            record(table, name + "_" + key, vals.get(key))
        paired[name] = vals.get("precision_90")
    if "gap" in scores and "residual" in scores:
        record(
            table,
            "delta_precision_90",
            paired["residual"] - paired["gap"] if ok else None,
        )
    if cost is not None:
        sums = []
        for times in cost:
            a = np.asarray(times, float)
            if a.shape != y.shape or not np.isfinite(a).all() or (a < 0).any():
                raise ValueError("Invalid duration")
            if ok:
                sums.append(np.einsum("ij,j->i", w, np.bincount(g, a * (y == 0))))
        record(table, "cost", ratio(sums[1], sums[0]) if ok else None)
    return table
