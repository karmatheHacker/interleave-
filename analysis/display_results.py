"""Produce the report and figures directly from the computed results."""

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(".mplconfig").resolve()))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from metrics import LIMITS, TARGETS, curve, matrix
from source import CANARY
import timing_sensitivity

SPLITS = ("dev", "test")
COLORS = ("#205a8c", "#b4481b")


def estimate(data, key, fmt=".1%", scale=1):
    value = data["point"][key]
    ci = data["ci95"][key]
    if value is None:
        return "NA"
    pt = format(value * scale, fmt)
    if not ci["valid"]:
        return pt + " [NA]"
    low, high = (format(ci[k] * scale, fmt) for k in ("low", "high"))
    return f"{pt} [{low}, {high}]"


def markdown(report):
    lines = [
        "# Interleave timing results",
        "",
        "Label 1 means a qualifying message arrived before the call. "
        "Label 0 means no such delivery was logged.",
        "",
        f"Brackets show 95% percentile intervals from {report['bootstrap_draws']:,} "
        "whole-session resamples per split. Test intervals hold the dev fit fixed.",
        "",
        "| Split | Sessions | Calls | Unanchored | Label 0 | Label 1 | Typed ahead | Unknown lag |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in SPLITS:
        n = report[split]["counts"]
        lines.append(
            f"| {split} | {n['sessions']} | {n['calls']:,} | {n['unanchored']} | "
            f"{n['label0']:,} | {n['label1']} | {n['typed_ahead']} | {n['unknown_queue']} |"
        )
    lines += [
        "",
        "Post-run format audit found "
        f"{report['dev']['counts']['notification_only_gaps']} dev and "
        f"{report['test']['counts']['notification_only_gaps']} test label-1 gaps "
        "with only task notifications. Both splits retain the registered labels.",
        "",
        "## Discrimination",
        "",
        "| Split | Score | AUROC | "
        + " | ".join(f"P at {t}% recall" for t in TARGETS)
        + " |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for split in SPLITS:
        data = report[split]
        for score in ("gap", "residual"):
            vals = [estimate(data, score + "_auroc", ".3f")]
            vals.extend(
                estimate(data, f"{score}_precision_{target}") for target in TARGETS
            )
            lines.append(f"| {split} | {score} | " + " | ".join(vals) + " |")
    test = report["test"]
    p = test["point"]
    if p["gap_flagged_90"]:
        lines += [
            "",
            f"At {p['gap_recall_90']:.1%} test recall, {p['gap_fp_90']} of "
            f"{p['gap_flagged_90']} raw-gap flags ({p['gap_false_share_90']:.1%}) had label 0. "
            f"At {p['residual_recall_90']:.1%} recall, {p['residual_fp_90']} of "
            f"{p['residual_tp_90'] + p['residual_fp_90']} residual flags had label 0.",
        ]
    lines += [
        "",
        "## Share below each gap limit",
        "",
        "| Split | Label | " + " | ".join(f"{t} s" for t in LIMITS) + " |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in SPLITS:
        for label in (0, 1):
            vals = [estimate(report[split], f"label{label}_under_{t}") for t in LIMITS]
            lines.append(f"| {split} | {label} | " + " | ".join(vals) + " |")
    lines += [
        "",
        "## Padding label-0 gaps",
        "",
        "Reply time runs from the prior tool event to the first qualifying delivery. "
        "The sampled policy draws one reply per gap with replacement.",
        "",
        "| Split | Original s | Reply p05 s | Padded s | Floor multiple | Sampled s | Sampled multiple |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for split in SPLITS:
        data = report[split]
        point = data["point"]
        totals = [
            format(point[k], ",.1f") if point[k] is not None else "NA"
            for k in ("original_s", "reply_floor_s", "reply_sample_s")
        ]
        lines.append(
            f"| {split} | {totals[0]} | {estimate(data, 'reply_q05_s', '.2f')} | "
            f"{totals[1]} | {estimate(data, 'reply_floor_ratio', '.2f')} | "
            f"{totals[2]} | {estimate(data, 'reply_sample_ratio', '.2f')} |"
        )
    if p["max_reply_s"] is not None:
        lines += [
            "",
            f"Longest test reply time was {p['max_reply_s']:,.1f} s. "
            f"Using the entire positive gap as latency gave test multiples of "
            f"{estimate(test, 'full_gap_floor_ratio', '.2f')} for the floor and "
            f"{estimate(test, 'full_gap_sample_ratio', '.2f')} for sampling.",
        ]
    state = {True: "met", False: "missed", None: "undefined"}
    d = {k: state[v] for k, v in report["hypotheses"].items()}
    lines += [
        "",
        "## Preregistered test checks",
        "",
        f"- **H1 {d['H1']}**. Residual minus raw precision at 90% recall was "
        f"{estimate(test, 'delta_precision_90', '+.2f', 100)} percentage points.",
        f"- **H2 {d['H2']}**. The under-10-second shares were "
        f"{p['label0_under_10']:.1%} for label 0 and {p['label1_under_10']:.1%} for label 1.",
        f"- **H3 {d['H3']}**. Fifth-percentile padding cost {p['reply_floor_ratio']:.2f} "
        "times original label-0 time.",
    ]
    lines += [""] + timing_sensitivity.markdown(report["sensitivity"])
    return "\n".join(lines) + "\n"


def chart(name, fig):
    folder = Path("figures")
    folder.mkdir(exist_ok=True)
    fig.savefig(folder / (name + ".png"), dpi=180, metadata={"Description": CANARY})
    plt.close(fig)


def point_ci(ax, x, data, key, color, label=None):
    ci = data["ci95"][key]
    value = data["point"][key]
    if value is not None:
        if ci["valid"]:
            ax.vlines(x, ci["low"], ci["high"], color=color, lw=2)
        ax.plot(x, value, "o", color=color, label=label, ms=6)


def plots(report, rows, model):
    plt.rcParams.update(
        {
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.2,
            "font.size": 10,
        }
    )
    fig, axes = plt.subplots(
        1, 2, figsize=(8.4, 3.7), sharey=True, layout="constrained"
    )
    for ax, split in zip(axes, SPLITS):
        g, y, size, _ = matrix([r for r in rows if r.split == split]).T
        for color, score, name in zip(
            COLORS, (g, g - (model.a + model.b * size)), ("Raw gap", "Residual")
        ):
            _, tp, fp = curve(score, y)
            ax.step(
                tp / y.sum(),
                tp / (tp + fp),
                where="pre",
                label=name,
                color=color,
                lw=1.3,
            )
        ax.axhline(y.mean(), color=".4", lw=1, ls="--", label="Label-1 share")
        ax.set(xlim=(0, 1.01), ylim=(0, 1.03), xlabel="Recall", title=split.title())
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    axes[0].set_ylabel("Precision")
    axes[1].legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 0.09))
    chart("precision", fig)

    fig, axes = plt.subplots(
        1, 2, figsize=(8.4, 3.7), sharey=True, layout="constrained"
    )
    for ax, split in zip(axes, SPLITS):
        for y, color in enumerate(COLORS):
            for j, t in enumerate(LIMITS):
                point_ci(
                    ax,
                    t + (y - 0.5) * 0.9,
                    report[split],
                    f"label{y}_under_{t}",
                    color,
                    f"Label {y}" if not j else None,
                )
        ax.set(
            title=split.title(),
            xlabel="Strict upper limit (seconds)",
            xticks=LIMITS,
            xlim=(3, 22),
            ylim=(-0.03, 1.03),
        )
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    axes[0].set_ylabel("Share of gaps below limit")
    axes[1].legend(frameon=False, loc="center right")
    fig.suptitle("Short gaps by label · 95% session intervals", fontsize=12)
    chart("speed", fig)

    fig, ax = plt.subplots(figsize=(6.6, 3.8), layout="constrained")
    for i, split in enumerate(SPLITS):
        for j, mode in enumerate(("floor", "sample")):
            point_ci(
                ax,
                j + (i - 0.5) * 0.23,
                report[split],
                f"reply_{mode}_ratio",
                COLORS[i],
                split.title() if j == 0 else None,
            )
    ax.axhline(1, ls=":", lw=1, color=".35")
    ax.axhline(3, ls="--", lw=1, color=".35", label="H3 boundary")
    ax.set(
        yscale="log",
        ylabel="Padded time / original time (log scale)",
        xticks=[0, 1],
        xticklabels=["Fifth-percentile floor", "Sampled reply"],
        xlim=(-0.48, 1.48),
        title="Label-0 padding cost · 95% session intervals",
    )
    ax.legend(loc="upper left", frameon=False)
    chart("padding", fig)


def render(report, rows, model):
    plots(report, rows, model)
    Path("RESULTS.md").write_text(markdown(report), encoding="utf-8", newline="\n")
