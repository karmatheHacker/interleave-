"""Synthetic S1 splice benchmark. Only original dev aggregates calibrate the detector."""

from math import exp, isclose, log
from pathlib import Path

import numpy as np

import changes
from evidence import DRAWS
from frozen import A, B, CUTOFF
from source import CANARY
import stress


PAIRS = 128
LENGTH = 256
INTERACTIVE = 0.10
AUTONOMOUS = 0.0
DIRECTIONS = {
    "supervised_to_autonomous": "Interactive → autonomous",
    "autonomous_to_supervised": "Autonomous → interactive",
}
FALSE_ALARMS = "false_alarms_per_1000"


def calibrate(dev):
    """Equivalent to changes.calibrate at the dev curve's inclusive P90 cutoff."""
    counts, point = dev["counts"], dev["point"]
    n, neg = counts["gaps"], counts["label0"]
    fp, tp = point["residual_fp_90"], point["residual_tp_90"]
    if not (
        0 < neg < n
        and counts["label1"] == n - neg
        and 0 <= fp <= neg
        and 0 <= tp <= n - neg
        and isclose(point["residual_threshold_90"], CUTOFF, rel_tol=0, abs_tol=1e-12)
    ):
        raise ValueError("Development counts or frozen cutoff mismatch")
    low, high = (fp + 0.5) / (neg + 1), (fp + tp + 0.5) / (n + 1)
    if high <= low:
        raise ValueError("Development flag rates must be ordered")
    return dict(low=low, high=high, threshold=log(20))


def _segment(stream, rate):
    spec = stress.Setting(rate=rate, length=LENGTH)
    trace = stress._simulate(np.random.default_rng(stream), spec, A, B, sessions=PAIRS)
    # Use the same timestamp flooring and anchors as the synthetic S1 benchmark.
    # Labels remain available for support counting only.
    _, sid, y, scores, _ = next(stress._views(trace, spec.resolution, A, B))
    return dict(sid=sid, gap=scores["gap"], size=trace[2].ravel(), y=y)


def _certify(table):
    """Keep identifiability and support failures distinct, retaining valid draw counts."""
    table["undefined"] = {}
    for k, value in table["point"].items():
        ci = table["ci95"][k]
        if table["status"] != "ok":
            reason = "insufficient support"
        elif value is None:
            reason = "unreached"
        elif ci["valid"] != DRAWS:
            reason = "incomplete interval"
        else:
            continue
        table["undefined"][k] = reason
        table["point"][k] = None
        ci.update(low=None, high=None)


def run(seed, dev):
    """Pass int(frozen_commit[:8], 16) and results.json's original dev object."""
    params = calibrate(dev)
    # changes.benchmark independently creates children 0 and 1 for cuts and draws.
    interactive, autonomous = np.random.SeedSequence(seed).spawn(4)[2:]
    result = changes.benchmark(
        _segment(interactive, INTERACTIVE),
        _segment(autonomous, AUTONOMOUS),
        params,
        seed,
    )
    for item in result["curve"]:
        for k in ("unspliced", *DIRECTIONS):
            _certify(item[k])
    return dict(
        canary=CANARY,
        synthetic=True,
        sensor="S1",
        pairs=PAIRS,
        length=LENGTH,
        interactive_rate=INTERACTIVE,
        autonomous_rate=AUTONOMOUS,
        resolution_s=stress.Setting().resolution,
        cutoff_s=CUTOFF,
        calibration=params,
        bootstrap_draws=DRAWS,
        **result,
    )


def _threshold(item):
    return f"log({exp(item['threshold']):.0f})" + (
        " primary" if item["primary"] else ""
    )


def _display(g, key):
    value, ci = g["point"][key], g["ci95"][key]
    if value is None:
        return f"NA · {g['undefined'][key]} ({ci['valid']} valid)"
    digits = 3 if key in ("censored", FALSE_ALARMS) else 1
    return f"{value:.{digits}f} [{ci['low']:.{digits}f}, {ci['high']:.{digits}f}]"


def _support(g):
    return " / ".join(f"{g[k]:,}" for k in ("sessions", "positives", "gaps"))


def _worst(curve):
    rates = {
        f"{_threshold(item)} · {label}": item[key]["point"]["censored"]
        for item in curve
        for key, label in DIRECTIONS.items()
        if item[key]["point"]["censored"] is not None
    }
    worst = max(rates.values(), default=None)
    return ", ".join(k for k, v in rates.items() if v == worst) or "NA"


def markdown(report):
    """Render saved aggregates. This never generates traces or reruns a detector."""
    curve = report["curve"]
    lines = [
        "### Synthetic change in delivery rate",
        "",
        f"Seed {report['seed']} generated {report['pairs']} independent pairs of "
        f"{report['length']} anchored calls per side. Interactive and autonomous here "
        f"mean delivery probabilities of {report['interactive_rate']:.0%} and "
        f"{report['autonomous_rate']:.0%} per call. Only the full-log S1 timing "
        "score enters the detector. These simulations cannot establish a handover, "
        "a hijacking or the presence of a person.",
        "",
        "We joined a random prefix to a random suffix. For the reverse direction "
        "each stream kept its sampled length. The CUSUM uses frozen development "
        "flag rates for negative gaps and all gaps. Its first crossing silently sets the starting "
        "state. We keep the detector running at the cut. Delay starts with the first "
        "post-cut call and ends at the first alert in the expected direction. Seconds "
        "sum observed gap times. The segment end censors missing alerts.",
        "",
        f"Brackets give 95% intervals from {report['bootstrap_draws']:,} whole-pair "
        "bootstrap draws, conditional on the cuts. Support counts pairs, positive gaps "
        "and all gaps. An unreached Kaplan–Meier percentile is NA. An incomplete "
        "interval means at least one draw did not reach that percentile. NA cells "
        "retain the number of defined bootstrap draws.",
        "",
        "| Threshold | Direction | Pairs / positives / gaps | Censored fraction | Median calls | P90 calls | Median seconds | P90 seconds |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for item in curve:
        for key, label in DIRECTIONS.items():
            g = item[key]
            values = [
                _display(g, k)
                for k in (
                    "censored",
                    "median_calls",
                    "p90_calls",
                    "median_seconds",
                    "p90_seconds",
                )
            ]
            lines.append(
                "| "
                + " | ".join([_threshold(item), label, _support(g), *values])
                + " |"
            )
    lines += [
        "",
        "Highest censored fraction at the primary threshold — "
        f"**{_worst([c for c in curve if c['primary']])}**. "
        f"Descriptive maximum across thresholds — **{_worst(curve)}**.",
        "",
        "**No-switch control.** Both original streams run separately from a fresh "
        "state. We pool subsequent alerts over all unspliced calls in each pair.",
        "",
        "| Threshold | Pairs / positives / gaps | False alarms per 1,000 calls |",
        "|---|---:|---:|",
    ]
    for item in curve:
        g = item["unspliced"]
        lines.append(
            f"| {_threshold(item)} | {_support(g)} | {_display(g, FALSE_ALARMS)} |"
        )
    lines += [
        "",
        "![Synthetic delay and censoring versus false alarms](figures/switch.png)",
    ]
    return "\n".join(lines)


def plot(report, path="figures/switch.png"):
    """Trade-off at the prespecified thresholds. Never plot a missing delay as zero."""
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import PercentFormatter

    curve = report["curve"]
    colors = ("#016c64", "#a43b41")
    markers = ("^", "o", "s")
    ink = "#193341"
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.1), sharex=True)
    fig.subplots_adjust(left=0.075, right=0.96, bottom=0.19, top=0.70, wspace=0.23)
    fig.text(
        0.04,
        0.91,
        "Synthetic S1 change detection",
        fontsize=17,
        color=ink,
        weight="bold",
    )
    legend = [
        Line2D([], [], lw=2, color=color, label=label)
        for color, label in zip(colors, DIRECTIONS.values())
    ] + [
        Line2D([], [], ls="", marker=marker, color=ink, label=_threshold(item))
        for item, marker in zip(curve, markers)
    ]
    fig.legend(
        handles=legend,
        loc="upper left",
        bbox_to_anchor=(0.03, 0.885),
        frameon=False,
        ncol=5,
        fontsize=9,
        labelcolor=ink,
    )
    right = 0.1
    for ax, key, title in zip(
        axes,
        ("median_calls", "censored"),
        ("Median delay in calls", "No correct alert before censoring"),
    ):
        top = 1.0
        shown = 0
        for direction, color in zip(DIRECTIONS, colors):
            xs, ys = [], []
            for item, marker in zip(curve, markers):
                control, spliced = item["unspliced"], item[direction]
                x, y = control["point"][FALSE_ALARMS], spliced["point"][key]
                xs.append(x)
                ys.append(y)
                if x is None or y is None:
                    continue
                cx, cy = control["ci95"][FALSE_ALARMS], spliced["ci95"][key]
                right = max(right, x, cx["high"])
                top = max(top, y, cy["high"])
                ax.hlines(y, cx["low"], cx["high"], color=color, lw=2.5, alpha=0.45)
                ax.vlines(x, cy["low"], cy["high"], color=color, lw=2.5, alpha=0.45)
                ax.scatter(
                    x, y, marker=marker, s=72, color=color, edgecolor="white", zorder=3
                )
                shown += 1
            ax.plot(xs, ys, color=color, lw=1.4, zorder=1)
        ax.set_title(title, loc="left", fontsize=12, pad=10, weight="bold", color=ink)
        if not shown:
            ax.text(
                0.5,
                0.5,
                "NA at all thresholds",
                transform=ax.transAxes,
                ha="center",
                color=ink,
            )
        ax.set_ylim(-0.04 * top, 1.06 * top)
        if key == "censored":
            ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.spines[:].set_visible(False)
        ax.grid(color="#dde5e9", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, colors=ink)
        ax.set_xlabel("False alarms per 1,000 unspliced calls", color=ink, labelpad=8)
    axes[0].set_xlim(-0.04 * right, 1.06 * right)
    fig.text(
        0.04,
        0.035,
        "Bars show 95% paired bootstrap intervals. Missing markers indicate NA. "
        "Simulated rate changes cannot identify an operator.",
        fontsize=9,
        color=ink,
    )
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, metadata={"Description": CANARY})
    plt.close(fig)
