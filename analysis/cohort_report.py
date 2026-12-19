"""Render three parallel columns from saved SWE-chat estimates only."""

from evidence import DRAWS, MIN_POSITIVES, MIN_SESSIONS
from frozen import CUTOFF


def _row(name, cells):
    return f"| {name} | " + " | ".join(cells) + " |"


def _header(title, cohorts):
    labels = ("Cohort 1, registered primary", "Cohort 2, new", "Pooled, descriptive")
    return [
        _row(
            title,
            (
                f"{label} ({c['primary']['sessions']:,})"
                for label, c in zip(labels, cohorts, strict=True)
            ),
        ),
        "|---|---:|---:|---:|",
    ]


def _supported(table):
    return (
        table is not None
        and table["status"] == "ok"
        and table["sessions"] >= MIN_SESSIONS
        and MIN_POSITIVES <= table["positives"] < table["gaps"]
    )


def _estimate(table, key, spec=".3f"):
    if not _supported(table):
        return "NA"
    ci = table["ci95"][key]
    if ci["valid"] != DRAWS:
        return f"NA ({ci['valid']:,} valid)"
    values = table["point"][key], ci["low"], ci["high"]
    if None in values:
        return "NA"
    if spec == "pp":
        values = [v * 100 for v in values]
        spec = "+.1f"
    point, lo, hi = (format(v, spec) for v in values)
    return f"{point} [{lo}, {hi}]"


def _counts(table):
    return f"{table['sessions']:,} / {table['positives']:,} / {table['gaps']:,}"


def _timing(cohorts, rule, title):
    tables = [c[rule] for c in cohorts]
    lines = _header(title, cohorts)
    lines.append(_row("Sessions / positives / gaps", map(_counts, tables)))
    for name, key, spec in (
        ("Raw AUROC", "gap_auroc", ".3f"),
        ("Residual AUROC", "residual_auroc", ".3f"),
        ("Raw P90", "gap_precision_90", ".1%"),
        ("Residual P90", "residual_precision_90", ".1%"),
        ("H1 · Paired gain in points", "delta_precision_90", "pp"),
        ("H2 · Under 10 s, label 0", "label0_under_10", ".2%"),
        ("H2 · Under 10 s, label 1", "label1_under_10", ".2%"),
        ("Reply 5th percentile (s)", "reply_q05_s", ".2f"),
        ("H3 · Padded / original time", "reply_floor_ratio", ".2f"),
    ):
        lines.append(_row(name, (_estimate(t, key, spec) for t in tables)))
    decisions = {None: "NA", True: "met", False: "missed"}
    lines.append(
        _row(
            "H1 / H2 / H3",
            (
                " / ".join(decisions[t["hypotheses"][h]] for h in ("H1", "H2", "H3"))
                for t in tables
            ),
        )
    )
    return lines


def _frequency(cohorts):
    tables = [c["intensity"] for c in cohorts]
    lines = _header("Primary delivery frequency", cohorts)
    for name, key in (
        ("Spearman per 100 gaps", "rho"),
        ("Spearman per active hour", "rho_hour"),
        ("Macro-F1", "macro_f1"),
    ):
        lines.append(_row(name, (_estimate(t, key) for t in tables)))
    for i, label in enumerate(tables[0]["bins"]):
        lines.append(
            _row(
                "Logged " + label,
                (
                    " / ".join(map(str, t["confusion_counts"][i]))
                    if t["confusion_counts"]
                    else "NA"
                    for t in tables
                ),
            )
        )
    for k in tables[0]["stability"]:
        lines.append(
            _row(
                f"Agreement at {k} calls",
                (_estimate(t["stability"][k], "agreement", ".1%") for t in tables),
            )
        )
    return lines


def _strata(cohorts):
    sets = [c["strata"] for c in cohorts]
    names = sorted(set().union(*sets))
    visible = [n for n in names if not n.startswith(("repo/", "contributor/"))]
    lines = _header("Primary strata", cohorts)
    lines.append(
        _row(
            "Newly supported vs cohort 1",
            [
                "Reference",
                *(
                    ", ".join(
                        n
                        for n in visible
                        if _supported(s.get(n)) and not _supported(sets[0].get(n))
                    )
                    or "None"
                    for s in sets[1:]
                ),
            ],
        )
    )
    for name in visible:
        cells = []
        for groups in sets:
            group = groups.get(name)
            if group is None:
                cells.append("Absent")
            elif not _supported(group):
                cells.append(_counts(group) + "<br>NA")
            else:
                cells.append(
                    "<br>".join(
                        [
                            _counts(group),
                            _estimate(group, "residual_auroc"),
                            _estimate(group, "residual_precision_90", ".1%"),
                        ]
                    )
                )
        lines.append(_row(name, cells))
    for family in ("repo", "contributor"):
        cells = []
        for groups in sets:
            members = [t for n, t in groups.items() if n.startswith(family + "/")]
            if any(_supported(t) for t in members):
                raise ValueError("Unexpectedly supported capped group")
            largest = max((t["sessions"] for t in members), default=0)
            cells.append(f"{len(members):,} groups, max {largest} sessions")
        lines.append(_row(f"{family} (NA)", cells))
    return lines


def render(first, second, pooled):
    """Keep cohort 1 unchanged and display separately estimated pooled statistics."""
    cohorts = first, second, pooled
    for rule in ("primary", "refined"):
        for key in ("sessions", "positives", "gaps"):
            if pooled[rule][key] != first[rule][key] + second[rule][key]:
                raise ValueError(f"Inconsistent pooled {rule} {key}")
    return "\n".join(
        [
            "## SWE-chat continuation",
            "",
            "Cohort 1 uses the saved primary evaluation. Cohort 2 continues the same "
            "candidate order and cumulative caps. We registered the continuation after "
            "seeing cohort 1. The pooled column is descriptive.",
            "",
            f"Brackets show 95% intervals from {DRAWS:,} whole-session bootstrap draws. "
            "P90 is precision at the highest inclusive threshold reaching 90% recall "
            "in each column. H1 requires a positive residual gain. H2 requires at least "
            "70% of negatives and at most 5% of positives under 10 seconds. H3 requires "
            "less than three times the original negative time with a reply-latency floor "
            "at the fifth percentile. Decisions use unrounded estimates.",
            "",
            *_timing(cohorts, "primary", "Primary labels"),
            "",
            *_timing(cohorts, "refined", "Refined labels (label_v2)"),
            "",
            f"The frozen residual cutoff is {CUTOFF} s. Each logged bin lists session "
            "counts predicted as none / loose / close. Agreement compares the prefix "
            "and final predicted bins for sessions reaching that prefix.",
            "",
            *_frequency(cohorts),
            "",
            f"Strata need {MIN_SESSIONS} sessions, {MIN_POSITIVES} positive gaps and "
            "both classes. Each cell gives sessions / positives / gaps, then residual "
            "AUROC and residual P90. NA means insufficient support or incomplete draws. "
            "Strata overlap.",
            "",
            *_strata(cohorts),
            "",
        ]
    )
