"""Paired replay ranking metrics with a dev-fitted ridge logistic model."""

import numpy as np

from metrics import interval, rank_stats

FEATURES = ("residual", "surprise")


def _features(rows):
    x = np.asarray([(r["residual"], r["surprise"]) for r in rows], float).reshape(-1, 2)
    if not np.isfinite(x).all():
        raise ValueError("Expected finite residual and surprise scores")
    return x


def _labels(rows):
    y = np.asarray([r["y"] for r in rows], float)
    if not np.isin(y, (0, 1)).all():
        raise ValueError("Expected binary replay labels")
    return y


def _sigmoid(z):
    return np.exp(-np.logaddexp(0, -z))


def _fit(x, y):
    """Minimize summed negative log likelihood + 0.5 * squared slope norm."""
    if not len(y) or np.ptp(y) == 0:
        return None
    mean, scale = x.mean(axis=0), x.std(axis=0)
    # A constant predictor contributes zero and has zero ridge coefficient.
    constant = np.ptp(x, axis=0) == 0
    mean[constant], scale[constant] = x[0, constant], 1.0
    design = np.column_stack((np.ones(len(y)), (x - mean) / scale))
    penalty = np.diag([0.0, 1.0, 1.0])
    beta = np.zeros(3)
    beta[0] = np.log(y.sum() / (len(y) - y.sum()))

    def loss(b):
        nll = np.logaddexp(0, (1 - 2 * y) * (design @ b)).sum()
        return nll + 0.5 * (b[1:] @ b[1:])

    for _ in range(100):
        p = _sigmoid(design @ beta)
        gradient = design.T @ (p - y) + penalty @ beta
        hessian = (design.T * (p * (1 - p))) @ design + penalty
        step = np.linalg.solve(hessian, gradient)
        if gradient @ step < 1e-15:
            return {
                "features": list(FEATURES),
                "mean": mean.tolist(),
                "scale": scale.tolist(),
                "intercept": float(beta[0]),
                "slopes": beta[1:].tolist(),
                "C": 1.0,
            }
        baseline = loss(beta)
        while loss(beta - step) > baseline + 1e-13 * max(1, baseline):
            step *= 0.5
        beta -= step
    raise ArithmeticError("Replay ridge logistic fit failed to converge")


def fit_logistic(dev):
    """Return JSON-ready coefficients in FEATURES order, or None for one class."""
    return _fit(_features(dev), _labels(dev))


def _predict(params, x):
    z = (x - params["mean"]) / params["scale"]
    return _sigmoid(params["intercept"] + z @ params["slopes"])


def predict(params, rows):
    """Predict probabilities from a frozen fit. No labels or session IDs needed."""
    if params is None:
        raise ValueError("A two-class dev fit is required for prediction")
    return _predict(params, _features(rows))


def _stats(x, y, model):
    combined = _predict(model, x) if model is not None else None
    out = {}
    for name, score in zip((*FEATURES, "combined"), (*x.T, combined)):
        out.update({f"{name}_{k}": v for k, v in rank_stats(score, y).items()})
    precision = out["combined_precision_90"]
    out["delta_precision_90"] = (
        precision - out["residual_precision_90"] if precision is not None else None
    )
    return out


def evaluate(dev, rows, *, test=False, seed=20261214, draws=1000, sessions=None):
    """Evaluate paired scores, refitting only on dev bootstrap replicates.

    Pass the same rows twice for dev. On test, all fits and standardization
    parameters come from dev. Include sessions without eligible rows in sessions.
    """
    x, y = _features(rows), _labels(rows)
    model = fit_logistic(dev)
    point = _stats(x, y, model)
    ids = (
        list(sessions)
        if sessions is not None
        else sorted({r["session_id"] for r in rows})
    )
    groups = {sid: [] for sid in ids}
    if len(groups) != len(ids):
        raise ValueError("Duplicate session in the sampling frame")
    for i, row in enumerate(rows):
        if row["session_id"] not in groups:
            raise ValueError("Row outside the session sampling frame")
        groups[row["session_id"]].append(i)
    clusters = [np.array(group, dtype=int) for group in groups.values()]
    rng = np.random.default_rng(seed)
    reps = []
    n = len(clusters)
    if n:
        for sample in rng.integers(n, size=(draws, n)):
            idx = np.concatenate([clusters[i] for i in sample])
            xs, ys = x[idx], y[idx]
            fitted = model if test else _fit(xs, ys)
            reps.append(_stats(xs, ys, fitted))
    return {
        "point": point,
        "ci95": {k: interval([r[k] for r in reps]) for k in point},
        "logistic": model,
        "counts": {
            "sessions": n,
            "sessions_with_rows": sum(bool(group) for group in groups.values()),
            "rows": len(rows),
            "label0": int((y == 0).sum()),
            "label1": int(y.sum()),
        },
        "seed": seed,
        "draws": draws,
    }
