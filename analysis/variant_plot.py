"""Class-normalized masses expose score ties without smoothing."""

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(".mplconfig").resolve()))
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np

from source import CANARY


def plot(rows, scores):
    y = np.array([r["label_v2"] for r in rows])
    colors = ["#155973", "#c1501c"]
    labels = [f"No delivery (n = {(y == 0).sum()})", f"Delivery (n = {(y == 1).sum()})"]
    scales = {
        "v1": (
            "V1    Next-call surprise",
            "Bits",
            sorted(-np.log2((i + 0.5) / 6) for i in range(6)),
        ),
        "v2": ("V2    Objective mismatch", "Mean mismatch", [i / 6 for i in range(7)]),
        "v2_strong": (
            "V2    Stronger twin",
            "Mean mismatch",
            [i / 6 for i in range(7)],
        ),
        "v3": ("V3    Direct novelty", "Mean rating", [i / 3 for i in range(10)]),
    }
    with plt.rc_context(
        {
            "font.size": 9,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.spines.left": False,
            "axes.edgecolor": "#9da6aa",
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "font.family": "DejaVu Sans",
        }
    ):
        fig, axes = plt.subplots(
            1, len(scores), figsize=(4 * len(scores), 3.75), sharey=True
        )
        for ax, key in zip(axes, scores):
            title, unit, levels = scales[key]
            x = np.arange(len(levels))
            observed = np.array([r[key] for r in rows])
            for cls in (0, 1):
                mass = np.array(
                    [np.isclose(observed[y == cls], v).mean() for v in levels]
                )
                if not np.isclose(mass.sum(), 1):
                    raise ArithmeticError("Score outside registered grid")
                ax.bar(
                    x + (cls - 0.5) * 0.4,
                    mass,
                    width=0.38,
                    color=colors[cls],
                    label=labels[cls],
                )
            ax.set_xticks(
                x,
                [f"{v:.2f}".rstrip("0").rstrip(".") for v in levels],
                rotation=30 if len(x) > 8 else 0,
            )
            ax.tick_params(length=0, pad=5, labelsize=8)
            ax.set_ylim(0, 1.045)
            ax.set_title(title, pad=8)
            ax.set_xlabel(unit, labelpad=8)
            ax.yaxis.set_major_formatter(PercentFormatter(1))
            ax.set_axisbelow(True)
            ax.grid(axis="y", color="#dce1e4", linewidth=0.65)
        axes[0].set_ylabel("Share within label", labelpad=8)
        fig.legend(
            *axes[0].get_legend_handles_labels(),
            ncol=2,
            frameon=False,
            loc="upper right",
            bbox_to_anchor=(0.98, 0.995),
        )
        fig.text(
            0.065,
            0.935,
            "Dev replay scores by delivery label",
            fontsize=13,
            weight="bold",
            color="#162b34",
        )
        fig.subplots_adjust(left=0.07, right=0.99, bottom=0.22, top=0.78, wspace=0.15)
        Path("figures").mkdir(exist_ok=True)
        fig.savefig(
            "figures/replay_scores.png", dpi=180, metadata={"Description": CANARY}
        )
        plt.close(fig)
