"""Timing-only sensor proxies and simulated perturbations of frozen predictions.

The simulator has oracle access to labels for padding. It never changes the
gold labels, fits a detector, or calls a model. All intervals condition on the
same simulated realization, with whole sessions resampled by evidence.evaluate.
"""

from itertools import combinations
from pathlib import Path

import numpy as np

RESOLUTIONS = {"1ms": 1_000, "1s": 1_000_000, "10s": 10_000_000, "60s": 60_000_000}
BUDGETS = (1, 5, 30, 120)
JITTER = (0.5, 2, 10)
MISSING = (5, 20, 50)
SENSORS = {
    "S1": "Full log, gap and frozen residual",
    "S2": "Previous assistant timestamp to call, proxy for API timing",
    "S3": "Tool call/result timestamps, proxy for effects, same raw gap as S1",
    "S4": "Unavailable, no linked external effects",
}
LIMITS = {
    f"{score}_{metric}": limit
    for score in ("gap", "residual")
    for metric, limit in (("auroc", 0.80), ("precision_90", 0.50))
}


def _preceding(sid, values):
    """Exclusive cumulative sum within each contiguous session."""
    if not len(sid):
        return np.zeros(0)
    starts = np.flatnonzero(np.r_[True, sid[1:] != sid[:-1]])
    total = np.r_[0.0, np.cumsum(values, dtype=float)]
    return total[:-1] - np.repeat(total[starts], np.diff(np.r_[starts, len(sid)]))


def _padding(data, dev, a, b, rng):
    """Return added seconds. Empirical and length-aware targets share draws."""
    gap = data["gap"]
    eligible = np.flatnonzero(dev["y"] == 1)
    policies = dict.fromkeys(("uniform", "sampled", "length_aware", "reading"))
    if not len(eligible):
        return policies

    negative = data["y"] == 0
    n = int(negative.sum())

    def delay(target):
        extra = np.zeros(len(gap))
        extra[negative] = np.maximum(0, target - gap[negative])
        return extra

    high = np.quantile(dev["gap"][eligible], 0.95)
    policies["uniform"] = delay(rng.uniform(0, high, n))
    draw = rng.choice(eligible, size=n, replace=True)
    policies["sampled"] = delay(dev["gap"][draw])
    policies["length_aware"] = delay(
        dev["gap"][draw] + b * (data["size"][negative] - dev["size"][draw])
    )

    # Preceding output length approximates how much there was to read.
    usable = eligible[dev["prior_chars"][eligible] > 0]
    if len(usable):
        excess = np.maximum(0, dev["gap"][usable] - a - b * dev["size"][usable])
        rate = np.median(excess / dev["prior_chars"][usable])
        predicted = np.maximum(0, a + b * data["size"][negative])
        policies["reading"] = delay(predicted + rate * data["prior_chars"][negative])
    return policies


def _budget(sid, extra, seconds):
    """Spend in event order, allowing a partial delay on the last event."""
    return np.minimum(extra, np.maximum(seconds - _preceding(sid, extra), 0))


def _us(seconds):
    return np.rint(seconds * 1_000_000).astype(np.int64)


def _interval(start, end, resolution=1):
    # Floor timestamps, never the elapsed time. Preserve log order on inversions.
    ticks = end // resolution - start // resolution
    return np.maximum(ticks, 0) * (resolution / 1_000_000)


def _endpoint_draws(sid, start, end, rng):
    """Use a session/time key as an event proxy so adjacent gaps share noise."""
    keys = np.column_stack((np.tile(sid, 2), np.r_[start, end]))
    unique, index = np.unique(keys, axis=0, return_inverse=True)
    return rng.random(len(unique))[index].reshape(2, -1)


def _fast(data):
    """Classify by session median observed delivery latency, never typing speed."""
    sid, reply = data["sid"], data["reply"]
    known = np.isfinite(reply) & (data["y"] == 1)
    medians = np.full(len(sid), np.nan)
    for rows in np.split(np.arange(len(sid)), np.flatnonzero(sid[1:] != sid[:-1]) + 1):
        observed = reply[rows][known[rows]]
        if len(observed):
            medians[rows] = np.median(observed)
    return medians < 10, medians >= 10


def _extrema(cells):
    """Keep ties and failures visible even when intermediate levels are NA."""
    groups = {}
    for cell in cells:
        groups.setdefault(cell["family"], []).append(cell)
    groups["sensors_1ms"] = [c for c in groups["sensors"] if c["level"] == "1ms"]
    for sensor in SENSORS:
        name = "resolution" if sensor == "S1" else "resolution_" + sensor
        groups[name] = [c for c in groups["sensors"] if c["sensor"] == sensor]
    for family in ("budget", "jitter", "missing"):
        groups[family] = groups["baseline"] + groups[family]

    summary = {}
    for family, group in groups.items():
        ordered = family in {"budget", "jitter", "missing"} or family.startswith(
            "resolution"
        )
        summary[family] = {}
        for key, cutoff in LIMITS.items():
            values = {
                c["scenario"]: c["point"][key]
                for c in group
                if c["point"].get(key) is not None
            }
            failed = [name for name, value in values.items() if value < cutoff]
            best = max(values, key=values.get, default=None)
            worst = min(values, key=values.get, default=None)
            summary[family][key] = {
                "best": best,
                "worst": worst,
                "worst_ties": [k for k in values if values[k] == values[worst]],
                "first_failure": failed[0] if ordered and failed else None,
                "failures": failed,
            }
    return summary


def run(data, dev, a, b, seed):
    """Use contiguous sessions in event order, seconds and integer character counts."""
    from evidence import evaluate

    sid, y, gap = data["sid"], data["y"], data["gap"]
    predicted = a + b * data["size"]
    cells = []

    def add(
        family, level, observed, *, sensor="S1", keep=None, added=None, reason=None
    ):
        name = sensor if family == "sensors" else family
        scenario = f"{name}/{level}" if level else name
        if family == "pair":
            scenario = level
        if keep is None:
            keep = slice(None)
        if reason:
            keep = slice(0, 0)
        scores = {"gap": observed[keep]}
        if sensor == "S1":
            scores["residual"] = observed[keep] - predicted[keep]
        cost = None if added is None else (gap[keep], (gap + added)[keep])
        evidence = evaluate(sid[keep], y[keep], scores, seed=seed, cost=cost)
        cells.append(
            dict(
                scenario=scenario,
                family=family,
                level=level,
                sensor=sensor,
                unavailable=reason,
                **evidence,
            )
        )

    add("baseline", "", gap)
    end = _us(data["end"])
    start = end - _us(gap)
    prev = data["prev_assistant_s"]
    valid = np.isfinite(prev)
    prev_start = end - _us(np.where(valid, prev, 0))
    for label, resolution in RESOLUTIONS.items():
        raw = _interval(start, end, resolution)
        add("sensors", label, raw)
        proxy = _interval(prev_start, end, resolution)
        add("sensors", label, proxy, sensor="S2", keep=valid)
        add("sensors", label, raw, sensor="S3")
        add("sensors", label, gap, sensor="S4", reason=SENSORS["S4"])

    padding_rng, jitter_rng, missing_rng = [
        np.random.default_rng(child) for child in np.random.SeedSequence(seed).spawn(3)
    ]
    policies = _padding(data, dev, a, b, padding_rng)
    zero = np.zeros(len(gap))
    unavailable = "Missing eligible dev targets"
    for name, extra in policies.items():
        reason = unavailable if extra is None else None
        added = zero if extra is None else extra
        add("padding", name, gap + added, added=added, reason=reason)
    full = policies["length_aware"]
    for limit in BUDGETS:
        reason = unavailable if full is None else None
        added = zero if full is None else _budget(sid, full, limit)
        add("budget", f"{limit}s", gap + added, added=added, reason=reason)

    noise = 2 * _endpoint_draws(sid, start, end, jitter_rng) - 1
    loss = _endpoint_draws(sid, start, end, missing_rng).min(axis=0)
    for width in JITTER:
        left, right = _us(noise * width)
        add("jitter", f"{width}s", _interval(start + left, end + right))
    for percent in MISSING:
        add("missing", f"{percent}%", gap, keep=loss >= percent / 100)

    # Exactly six registered pairs. Preserve downstream clock shifts on padding.
    severe = ("padding/length_aware", "jitter/10s", "S1/60s", "missing/50%")
    for pair in combinations(severe, 2):
        padded = severe[0] in pair
        reason = unavailable if padded and full is None else None
        extra = full if padded and full is not None else zero
        shift = _preceding(sid, extra)
        begin, finish = start + _us(shift), end + _us(shift + extra)
        if severe[1] in pair:
            left, right = _us(noise * 10)
            begin, finish = begin + left, finish + right
        resolution = RESOLUTIONS["60s"] if severe[2] in pair else 1
        add(
            "pair",
            " + ".join(pair),
            _interval(begin, finish, resolution),
            keep=loss >= 0.5 if severe[3] in pair else None,
            added=extra if padded else None,
            reason=reason,
        )
    fast, slow = _fast(data)
    add("speed", "fast", gap, keep=fast)
    add("speed", "slow", gap, keep=slow)
    post = np.asarray(data["post_compaction"], dtype=bool)
    add("compaction", "before", gap, keep=~post)
    add("compaction", "after", gap, keep=post)
    return {
        "seed": seed,
        "cells": cells,
        "extrema": _extrema(cells),
        "sensors": SENSORS,
        "limits": LIMITS,
        "delegation": "Unavailable from parent-only traces",
    }


def plot(result, path="figures/robustness.png"):
    """Show session intervals and distinguish missing evidence from low scores."""
    import matplotlib.pyplot as plt
    from source import CANARY

    cells = {c["scenario"]: c for c in result["cells"]}
    panels = [
        ("Sensors at 1 ms", [f"{s}/1ms" for s in SENSORS], list(SENSORS)),
        ("S1   Full log", [f"S1/{r}" for r in RESOLUTIONS], list(RESOLUTIONS)),
        ("S2   Assistant timing", [f"S2/{r}" for r in RESOLUTIONS], list(RESOLUTIONS)),
        ("S3   Tool timing", [f"S3/{r}" for r in RESOLUTIONS], list(RESOLUTIONS)),
        (
            "Simulated padding",
            ["padding/" + s for s in ("uniform", "sampled", "length_aware", "reading")],
            ["Uniform", "Sampled", "Residual", "Reading"],
        ),
        (
            "Added time budget per session",
            ["baseline", *(f"budget/{v}s" for v in BUDGETS)],
            ["0s", *(f"{v}s" for v in BUDGETS)],
        ),
        (
            "Clock jitter",
            ["baseline", *(f"jitter/{v}s" for v in JITTER)],
            ["0s", *(f"±{v}s" for v in JITTER)],
        ),
        (
            "Endpoint loss",
            ["baseline", *(f"missing/{v}%" for v in MISSING)],
            ["0%", *(f"{v}%" for v in MISSING)],
        ),
        (
            "Median reply time and compaction",
            ["speed/fast", "speed/slow", "compaction/before", "compaction/after"],
            ["<10s", "≥10s", "Before", "After"],
        ),
    ]
    series = [
        ("gap_auroc", "Gap AUROC", "#125e80", "o"),
        ("residual_auroc", "Residual AUROC", "#a04220", "o"),
        ("gap_precision_90", "Gap P90", "#125e80", "^"),
        ("residual_precision_90", "Residual P90", "#a04220", "^"),
    ]
    fig, axes = plt.subplots(3, 3, figsize=(13.5, 9.6))
    fig.subplots_adjust(
        left=0.055, right=0.985, top=0.85, bottom=0.09, wspace=0.20, hspace=0.58
    )
    for ax, (title, names, labels) in zip(axes.flat, panels):
        rows = [cells[name] for name in names]
        for i, (key, label, color, marker) in enumerate(series):
            x = np.arange(len(rows)) + (i - 1.5) * 0.08
            values = np.array([row["point"].get(key) for row in rows], dtype=float)
            for xi, row in zip(x, rows):
                ci = row["ci95"].get(key)
                if ci and ci["low"] is not None:
                    ax.vlines(xi, ci["low"], ci["high"], color, alpha=0.65, lw=1.8)
            ordered = rows[-1]["family"] not in ("padding", "compaction")
            style = ("-" if marker == "o" else "--") if ordered else "none"
            ax.plot(
                x,
                values,
                color=color,
                marker=marker,
                ls=style,
                lw=1.2,
                ms=5,
                label=label,
            )
        for i, row in enumerate(rows):
            if row["point"].get("gap_auroc") is None:
                ax.text(i, 0.4, "NA", ha="center", color="#65788c")
            cost = row["point"].get("cost")
            if cost is not None:
                labels[i] += f"\n{cost:.2f}×"
        ax.set_title(title, loc="left", weight="bold", fontsize=11, color="#24354b")
        ax.set_xticks(range(len(labels)), labels)
        ax.set_yticks([0, 0.5, 0.8, 1])
        ax.set(xlim=(-0.45, len(labels) - 0.55), ylim=(-0.04, 1.04))
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, labelsize=9, pad=6)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dce2ea")
    fig.text(
        0.04,
        0.945,
        "Timing evidence under simulated perturbations",
        size=17,
        weight="bold",
        color="#24354b",
    )
    fig.legend(
        *axes[0, 0].get_legend_handles_labels(),
        ncol=4,
        frameon=False,
        loc="upper right",
        bbox_to_anchor=(0.995, 0.975),
    )
    fig.text(
        0.04,
        0.905,
        "P90 is precision at 90% recall. Bars show 95% session intervals. "
        "Multiples compare padded and original negative-gap time.",
        color="#344962",
    )
    fig.text(
        0.04,
        0.02,
        "S2 and S3 use log proxies. S4 lacks linked external events. "
        "NA marks unavailable or insufficient evidence.",
        color="#344962",
    )
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, metadata={"Description": CANARY})
    plt.close(fig)
