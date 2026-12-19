"""Offline prototype for a change in the rate of flags. No identity inference."""

from math import isfinite, log

import numpy as np

from evidence import record, support, weights
from frozen import A, B, CUTOFF


def _rows(data):
    sid = np.asarray(data["sid"])
    fields = [np.asarray(data[k], float) for k in ("gap", "size", "y")]
    if sid.ndim != 1 or any(v.shape != sid.shape for v in fields):
        raise ValueError(
            "Expected parallel session, duration, length and label vectors"
        )
    rows = np.column_stack(fields)
    if (
        not np.isfinite(rows).all()
        or (rows < 0).any()
        or not np.isin(rows[:, 2], (0, 1)).all()
    ):
        raise ValueError("Invalid duration, length or label")
    return sid, rows


def calibrate(dev):
    """Estimate Bernoulli rates on the development split only, then freeze."""
    _, rows = _rows(dev)
    gap, size, y = rows.T
    if len(np.unique(y)) != 2:
        raise ValueError("Development calibration needs both delivery labels")
    hit = gap - (A + B * size) >= CUTOFF

    def rate(flags):
        return (int(flags.sum()) + 0.5) / (len(flags) + 1)

    low, high = rate(hit[y == 0]), rate(hit)
    if high <= low:
        raise ValueError(
            "Development flag rates do not support the ordered alternative"
        )
    return dict(low=low, high=high, threshold=log(20))


class CUSUM:
    """Start one stream per session. The first crossing sets a silent baseline."""

    def __init__(self, params):
        low, high, threshold = (float(params[k]) for k in ("low", "high", "threshold"))
        if not 0 < low < high < 1 or not isfinite(threshold) or threshold <= 0:
            raise ValueError("Invalid Bernoulli rates or CUSUM threshold")
        self.increments = (log((1 - high) / (1 - low)), log(high / low))
        self.threshold = threshold
        self.call_index = 0
        self.high = None
        self.up = self.down = 0.0

    def update(self, gap, size):
        """Consume one anchored call and return an alert or None, without labels."""
        if not isfinite(gap) or not isfinite(size) or min(gap, size) < 0:
            raise ValueError("Invalid duration or input length")
        self.call_index += 1
        hit = gap - (A + B * size) >= CUTOFF
        step = self.increments[int(hit)]
        if self.high is not True:
            self.up = max(0.0, self.up + step)
        if self.high is not False:
            self.down = max(0.0, self.down - step)
        if max(self.up, self.down) < self.threshold:
            return None
        initial = self.high is None
        self.high = self.up >= self.threshold
        self.up = self.down = 0.0
        if initial:
            return None
        return dict(
            direction="increase" if self.high else "decrease",
            call_index=self.call_index,
        )


def _sessions(data):
    sid, rows = _rows(data)
    ids, groups = np.unique(sid, return_inverse=True)
    if not len(ids):
        raise ValueError("Expected nonempty matched segments")
    order = np.argsort(groups, kind="stable")
    return ids, np.split(rows[order], np.cumsum(np.bincount(groups))[:-1])


def _delay(before, after, direction, params):
    """Keep the stream running at the join. Include the first post-cut gap."""
    detector = CUSUM(params)
    for gap, size, _ in before:
        detector.update(gap, size)
    seconds = 0.0
    for calls, (gap, size, _) in enumerate(after, 1):
        seconds += gap
        alert = detector.update(gap, size)
        if alert and alert["direction"] == direction:
            return calls, seconds, True
    return len(after), seconds, False


def _quantiles(times, observed, w):
    """Kaplan–Meier quantiles with events before censoring at the same time."""
    order = np.argsort(times, kind="stable")
    first = np.r_[0, 1 + np.flatnonzero(np.diff(times[order]))]
    levels = times[order[first]]
    mass = w[:, order]
    exits = np.add.reduceat(mass, first, axis=1)
    events = np.add.reduceat(mass * observed[order], first, axis=1)
    risk = exits[:, ::-1].cumsum(axis=1)[:, ::-1]
    hazard = np.divide(events, risk, out=np.zeros(risk.shape), where=risk > 0)
    survival = np.cumprod(1 - hazard, axis=1)
    for tail in (0.5, 0.1):
        reached = survival <= tail + 1e-12
        yield np.where(reached.any(axis=1), levels[reached.argmax(axis=1)], np.nan)


def _support(pairs):
    # Treat the whole matched pair as one independent sampling unit.
    counts = [len(a) + len(b) for a, b in pairs]
    labels = np.concatenate([r[:, 2] for pair in pairs for r in pair])
    return support(np.repeat(np.arange(len(pairs)), counts), labels)


def _delays(pairs, direction, params, w):
    table = _support(pairs)
    metrics = {}
    if table["status"] == "ok":
        rows = [_delay(a, b, direction, params) for a, b in pairs]
        calls, seconds, observed = map(np.asarray, zip(*rows))
        metrics["censored"] = (w @ ~observed) / len(pairs)
        for unit, times in (("calls", calls), ("seconds", seconds)):
            median, p90 = _quantiles(times, observed, w)
            metrics["median_" + unit] = median
            metrics["p90_" + unit] = p90
    for name in (
        "censored",
        "median_calls",
        "p90_calls",
        "median_seconds",
        "p90_seconds",
    ):
        record(table, name, metrics.get(name))
    return table


def _controls(pairs, params, w):
    table = _support(pairs)
    rates = None
    if table["status"] == "ok":
        alarms, counts = [], []
        for pair in pairs:
            total = 0
            for rows in pair:
                detector = CUSUM(params)
                total += sum(
                    detector.update(gap, size) is not None for gap, size, _ in rows
                )
            alarms.append(total)
            counts.append(sum(map(len, pair)))
        rates = 1000 * (w @ alarms) / (w @ counts)
    record(table, "false_alarms_per_1000", rates)
    return table


def benchmark(supervised, autonomous, params, seed):
    """Benchmark matched numeric segments after independent data are available.

    Each sid is a unique pair ID shared by the two inputs. Rows in each segment
    must be in call order. Use a frozen-commit seed, independent of observations.
    Bootstrap whole pairs conditional on one random splice in each direction.
    Seconds measure summed gaps. Quantile intervals use identifiable draws only.
    """
    left, a = _sessions(supervised)
    right, b = _sessions(autonomous)
    if not np.array_equal(left, right):
        raise ValueError("Unmatched segment IDs")
    cuts, sampling = np.random.SeedSequence(seed).spawn(2)
    rng = np.random.default_rng(cuts)
    pairs = list(zip(a, b))
    forward, reverse = [], []
    for x, y in pairs:
        i, j = rng.integers(1, [len(x) + 1, len(y) + 1])
        forward.append((x[:i], y[-j:]))
        reverse.append((y[:j], x[-i:]))
    w = weights(len(pairs), sampling)
    curve = []
    for h in sorted({log(5), params["threshold"], log(100)}):
        settings = dict(params, threshold=h)
        curve.append(
            dict(
                threshold=h,
                primary=h == params["threshold"],
                unspliced=_controls(pairs, settings, w),
                supervised_to_autonomous=_delays(forward, "decrease", settings, w),
                autonomous_to_supervised=_delays(reverse, "increase", settings, w),
            )
        )
    return dict(seed=seed, curve=curve)
