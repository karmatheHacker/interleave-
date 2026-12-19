"""Repeat the timing checks on the fixed test split under both delivery rules."""

from dataclasses import replace

import cohort
import metrics
from traces import Row


def _refined(row: Row) -> Row:
    if row.gap_s is not None and (
        row.label_v2 not in (0, 1)
        or (row.label_v2 == 1) != (row.reply_v2_s is not None)
    ):
        raise ValueError("Missing or inconsistent v2 label and reply time")
    return replace(
        row,
        label=row.label_v2,
        reply_s=row.reply_v2_s,
        typed_ahead=row.typed_ahead_v2,
    )


def robustness(
    sessions_by_split: dict[str, dict[str, list[Row]]], original_fit: metrics.Fit
) -> dict:
    """Preserve cluster order, including sessions without calls, for paired draws."""
    test = sessions_by_split["test"]
    if not test:
        raise ValueError("Expected the original test session frame")
    refined = {sid: [_refined(r) for r in rows] for sid, rows in test.items()}
    result = {"all": {}, "never": {}}
    for label, sessions in (("label", test), ("label_v2", refined)):
        never = {sid: rows for sid, rows in sessions.items() if cohort.never(sid)}
        for name, subset in (("all", sessions), ("never", never)):
            if subset:
                data, _, _ = metrics.analyze(subset, "test", frozen=original_fit)
            else:
                # With no independent sessions there are no bootstrap draws.
                schema = result["all"][label]
                data = dict(
                    counts=dict.fromkeys(schema["counts"], 0),
                    point=dict.fromkeys(schema["point"]),
                    ci95={key: metrics.interval([]) for key in schema["point"]},
                    fit_ci95=None,
                )
            data["hypotheses"] = metrics.decisions(data["point"])
            result[name][label] = data
    return result


def _value(value, fmt=".1%"):
    return "NA" if value is None else format(value, fmt)


def markdown(summary: dict) -> list[str]:
    """Report sensitivity comparisons separately from the primary timing checks."""
    lines = [
        "## Test sensitivity to prior exposure and message rules",
        "",
        "The original dev fit stays fixed. The Never cohort excludes pilot and "
        "partially read sessions. The refined rule filters automatic deliveries "
        "and recomputes reply times. Each score pair lists raw gap first and "
        "residual second. H1 reports residual minus raw in percentage points.",
        "",
        "| Cohort | Rule | Sessions | Sessions with positives | Positives / gaps | AUROC | "
        + " | ".join(f"P at {t}%" for t in metrics.TARGETS)
        + " |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    checks = [
        "",
        "| Cohort | Rule | H1 precision change at 90% | H2 under 10 s (0 / 1) | H3 floor multiple |",
        "|---|---|---:|---:|---:|",
    ]
    sparse = []
    states = {True: "met", False: "missed", None: "undefined"}
    for group, variants in summary.items():
        for label, data in variants.items():
            p, counts = data["point"], data["counts"]
            rule = "Original" if label == "label" else "Refined"
            group_name = group.title()
            prefix = f"| {group_name} | {rule} | "
            scores = []
            for metric in ("auroc", *(f"precision_{t}" for t in metrics.TARGETS)):
                fmt = ".3f" if metric == "auroc" else ".1%"
                scores.append(
                    " / ".join(
                        _value(p[f"{score}_{metric}"], fmt)
                        for score in ("gap", "residual")
                    )
                )
            lines.append(
                prefix
                + f"{counts['sessions']} | {counts['sessions_with_positives']} | "
                + f"{counts['label1']} / {counts['gaps']} | "
                + " | ".join(scores)
                + " |"
            )
            if counts["sessions_with_positives"] < 5 or counts["label1"] < 10:
                sparse.append(f"{group_name} ({rule})")
            delta = p["delta_precision_90"]
            change = "NA" if delta is None else f"{100 * delta:+.2f} pp"
            shares = " / ".join(_value(p[f"label{y}_under_10"]) for y in (0, 1))
            ratio = _value(p["reply_floor_ratio"], ".2f")
            decisions = data["hypotheses"]
            checks.append(
                prefix
                + f"{change} ({states[decisions['H1']]}) | "
                + f"{shares} ({states[decisions['H2']]}) | "
                + f"{ratio} ({states[decisions['H3']]}) |"
            )
    lines.extend(checks)
    lines.extend(
        [
            "",
            "See [results.json](results.json) for 95% session intervals, defined draw "
            "counts, attained recalls, speed limits and both padding policies. "
            "NA indicates an undefined estimate.",
        ]
    )
    if sparse:
        lines += [
            "",
            "Few positive sessions or gaps in "
            + ", ".join(sparse)
            + ". These comparisons cannot support generalization.",
        ]
    return lines
