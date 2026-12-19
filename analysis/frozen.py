"""Prospective constants from the original Trace Commons dev sample only."""

REGISTRATION = "b19d4637d334f18a3e8935d86ddf506e36ee5b8d"
A = 6.917623579360926
B = 0.003550025383698413
CUTOFF = 16.450022943072387
BIN = 4.029304029304029


def verify(dev):
    from metrics import fit, rank_stats
    import numpy as np

    sid, gap, y, size, reply = (dev[k] for k in ("sid", "gap", "y", "size", "reply"))
    model = fit(np.column_stack([gap, y, size, reply]))
    threshold = rank_stats(gap - model.a - model.b * size, y)["threshold_90"]
    densities = [
        100 * y[sid == i].sum() / (sid == i).sum() for i in np.unique(sid[y == 1])
    ]
    if not np.allclose(
        [model.a, model.b, threshold, np.median(densities)],
        [A, B, CUTOFF, BIN],
        rtol=1e-12,
        atol=1e-14,
    ):
        raise ValueError("Original dev fit or threshold has changed")
