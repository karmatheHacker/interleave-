"""Render only the new evidence, leaving prior reported timing estimates intact."""

from pathlib import Path
import json
import math
from challenge import load, SEED
from evidence import DRAWS, MIN_SESSIONS, MIN_POSITIVES


def check(data):
    from release_check import validate

    validate(data)
    cells = data["stress"]["cells"]
    if not data["stress"]["synthetic"] or data["stress"]["seed"] != SEED:
        raise ValueError("Synthetic origin or seed missing")
    if len(cells) != 248 or len({(r["scenario"], r["sensor"]) for r in cells}) != 248:
        raise ValueError("Incomplete registered grid")

    def visit(obj):
        if isinstance(obj, list):
            for entry in obj:
                visit(entry)
        if not isinstance(obj, dict):
            return
        if "point" in obj:
            enough = (
                obj["sessions"] >= MIN_SESSIONS
                and MIN_POSITIVES <= obj["positives"] < obj["gaps"]
            )
            if obj["status"] == "ok" and not enough:
                raise ValueError("Unsupported group passed gate")
            if obj["point"].keys() != obj["ci95"].keys():
                raise ValueError("Missing intervals")
            for key, val in obj["point"].items():
                ci = obj["ci95"][key]
                if val is None:
                    continue
                if not enough or obj["status"] != "ok":
                    raise ValueError("Unsupported estimate")
                if not (
                    0 < ci["valid"] <= DRAWS
                    and all(math.isfinite(x) for x in (val, ci["low"], ci["high"]))
                    and ci["low"] <= ci["high"]
                ):
                    raise ValueError("Invalid interval")
        for v in obj.values():
            visit(v)

    visit(data)


def metric(r, key):
    val = r["point"].get(key)
    if val is None:
        return "NA"
    ci = r["ci95"][key]
    return f"{val:.3f} [{ci['low']:.3f}, {ci['high']:.3f}]"


def row(r, name, score):
    data = [name, f"{r['sessions']} / {r['positives']} / {r['gaps']}"]
    data.extend(
        metric(r, score + "_" + k)
        for k in ("auroc", "precision_90", "precision_80", "precision_60")
    )
    data.append(metric(r, "cost") if "cost" in r["point"] else "—")
    return "| " + " | ".join(data) + " |"


HEADER = [
    "| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |",
    "|---|---:|---:|---:|---:|---:|---:|",
]


def _support(g):
    return f"{g['sessions']} / {g['positives']} / {g['gaps']}"


def _lowest(values):
    scores = {k: v for k, v in values.items() if v is not None}
    if not scores:
        return "NA"
    low = min(scores.values())
    return ", ".join(k for k, v in scores.items() if v == low)


def _coverage(meta, primary):
    lines = [
        f"The sample contains {meta['eligible']} sessions from {meta['projects']} projects "
        f"and {meta['contributors']} contributor proxies. The contributor proxy is the commit author.",
    ]
    if "candidate_pool" not in meta:
        return lines
    lines += [
        "",
        f"Of {meta['metadata']:,} metadata records, {meta['candidate_pool']:,} entered the "
        f"seeded, project-interleaved queue. We checked {meta['checked']:,} primary transcripts, "
        f"excluded {meta['checked'] - meta['eligible']:,} of those and left {meta['unvisited']:,} "
        f"candidates unvisited. The largest project and contributor contributions were "
        f"{meta['maximum_per_project']} and {meta['maximum_per_contributor']} sessions, respectively.",
        "",
        "The release stores primary logs in two shards. We followed each metadata pointer "
        "only when it matched `transcripts/<session_id>.jsonl` or "
        "`transcripts1/<session_id>.jsonl` for the same session. Compact exports and "
        "sub-agent logs were ineligible.",
        "",
        "<details><summary>Enrollment filters and parser diagnostics</summary>",
        "",
        "| Exclusion reason | Records |",
        "|---|---:|",
    ]
    reasons = {
        "missing_metadata": "Missing session, repository or contributor ID",
        "other_harness": "Other harness",
        "no_anchored_tool_calls": "No anchored tool calls",
        "untimed_assistant_without_timed_calls": "Untimed assistant records without timed calls",
        "parse_identity": "Conflicting session IDs",
        "parse_KeyError": "Missing required parser field",
    }
    for reason, count in meta["exclusions"].items():
        lines.append(f"| {reasons.get(reason, reason.replace('_', ' '))} | {count:,} |")
    lines += [
        "",
        "| Parser diagnostic across enrolled sessions | Count |",
        "|---|---:|",
        *(f"| `{k}` | {v:,} |" for k, v in meta["diagnostics"].items()),
        "",
        "Diagnostics count records or events. A gap can contain multiple deliveries. "
        f"Among {primary['positives']:,} positive gaps, {meta['positives_unknown_lag']:,} "
        f"had unknown queue lag and {meta['positives_typed_ahead']:,} had at least one "
        "matched lag over two seconds. Queue status does not determine the primary label.",
        "",
        "</details>",
    ]
    return lines


def _strata(f):
    groups = {
        name: g
        for name, g in f["strata"].items()
        if not name.startswith(("repo/", "contributor/"))
    }
    lines = [
        "#### Variation across strata",
        "",
        "H1 gain is residual minus raw P90 on paired session draws. Task labels use "
        "the first qualifying instruction. Density uses logged deliveries. Strata "
        "overlap, and interval estimates do not adjust for selecting a minimum.",
        "",
        "| Stratum | Sessions / positives / gaps | Raw AUROC | Residual AUROC | Raw P90 | Residual P90 | H1 gain |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    keys = (
        "gap_auroc",
        "residual_auroc",
        "gap_precision_90",
        "residual_precision_90",
        "delta_precision_90",
    )
    for name, g in groups.items():
        values = " | ".join(metric(g, k) for k in keys)
        lines.append(f"| {name} | {_support(g)} | {values} |")

    def lowest(key):
        return _lowest({k: g["point"].get(key) for k, g in groups.items()})

    gains = {
        name: g["point"]["delta_precision_90"]
        for name, g in groups.items()
        if g["point"].get("delta_precision_90") is not None
    }
    if gains:
        exceptions = [k for k, v in gains.items() if v <= 0]
        lines += [
            "",
            (
                "No positive point gain in " + ", ".join(exceptions) + "."
                if exceptions
                else "Residual P90 increased in every supported stratum."
            ),
        ]
    lines += [
        "",
        f"The lowest supported residual AUROC occurred in **{lowest('residual_auroc')}**, "
        f"the lowest residual P90 in **{lowest('residual_precision_90')}** "
        f"and the smallest H1 gain in **{lowest('delta_precision_90')}**. "
        "Individual project and contributor estimates are NA under the sampling caps.",
    ]
    return lines


def _logo(f):
    def precise(g, k):
        if g["point"].get(k) is None:
            return "NA"
        ci = g["ci95"][k]
        return f"{g['point'][k]:.5f} [{ci['low']:.5f}, {ci['high']:.5f}]"

    groups = {
        k: v
        for k, v in f.get("logo", {}).items()
        if not k.startswith(("repo/", "contributor/"))
    }
    if not groups:
        return []
    lines = [
        "#### Leave-one-group-out checks",
        "",
        "Each S1 refit excludes matching development sessions. The paired drop is the "
        "frozen score’s performance minus the refit’s performance on the same held-out "
        "group. A negative drop favors the refit. NA includes exclusions that leave "
        "no usable fit. Project and contributor groups lack support.",
        "",
        "| Held-out group | Sessions / positives / gaps | Dev excluded | Refit AUROC | AUROC drop | Refit P90 | P90 drop | Status |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, g in groups.items():
        values = " | ".join(
            precise(g, k)
            for k in ("auroc", "drop_auroc", "precision_90", "drop_precision_90")
        )
        lines.append(
            f"| {name} | {_support(g)} | {g.get('excluded_dev_sessions', 'NA')} | {values} | {g['status']} |"
        )
    lines += [
        "",
        "S2 uses elapsed time from the previous assistant event. It has no fitted "
        "coefficients to exclude. The following estimates use that fixed proxy "
        "where the preceding timestamp was available.",
        "",
        *HEADER,
    ]
    lines += [
        row(g["S2"], name + " S2", "gap") for name, g in groups.items() if "S2" in g
    ]
    return lines


def _frequency(f):
    t = f["intensity"]
    lines = [
        "#### Session delivery frequency",
        "",
        "The frozen development cutoff flags gaps. Spearman correlations compare "
        "detected and logged positive-gap rates, weighting sessions equally. Active time "
        "caps each gap at five minutes and excludes zero-duration sessions from the "
        "hourly calculation. The bins cannot distinguish actor type 1 from type 6 or "
        "establish benign or malicious intent.",
        "",
        "| Group | Sessions / positives / gaps | ρ per 100 anchored calls | Macro-F1 | Hourly support | ρ per active hour |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, g in [("All", t), *f.get("intensity_strata", {}).items()]:
        if not name.startswith(("repo/", "contributor/")):
            lines.append(
                f"| {name} | {_support(g)} | {metric(g, 'rho')} | {metric(g, 'macro_f1')} | "
                f"{_support(g.get('hour_support', g))} | {metric(g, 'rho_hour')} |"
            )
    lines += [
        "",
        f"Lowest supported macro-F1 by stratum was in **{f.get('worst_intensity') or 'NA'}**. "
        "NA includes resamples with undefined correlations or bin scores.",
    ]
    bins = t.get("bins", [])
    if bins:
        lines += [
            "",
            "Each cell gives the session count and its share of **all** sessions with "
            f"a 95% interval. Support is {_support(t)} sessions / positives / gaps.",
            "",
            "| Logged bin | " + " | ".join(f"Detected {b}" for b in bins) + " |",
            "|---|---:|---:|---:|",
        ]
        for i, truth in enumerate(bins):
            values = []
            for j, pred in enumerate(bins):
                share = metric(t, f"cm_{truth}_{pred}")
                values.append(
                    f"{t['confusion_counts'][i][j]} · {share}"
                    if t.get("confusion_counts")
                    else "NA"
                )
            lines.append("| " + " | ".join([truth, *values]) + " |")
    if t.get("stability"):
        lines += [
            "",
            "Prefix stability compares the detected bin after the first eligible calls "
            "with the final detected bin. Only sessions reaching each prefix contribute. "
            "Changing cohorts and overlapping prefixes preclude a universal minimum number of detections.",
            "",
            "| Anchored calls | Sessions / positives / gaps | Mean detections | Agreement with final bin |",
            "|---:|---:|---:|---:|",
        ]
        for length, g in t["stability"].items():
            lines.append(
                f"| {length} | {_support(g)} | {metric(g, 'mean_detections')} | {metric(g, 'agreement')} |"
            )
    return lines


def _boundaries(robust):
    extrema = robust.get("extrema")
    if not extrema:
        return []
    limits = robust["limits"]
    lines = [
        "#### Perturbations of observed data",
        "",
        "We show the first tested level below each point cutoff in ordered sweeps. "
        "Budget, jitter and endpoint loss include the baseline. For unordered policies "
        "or groups we list every failing setting. None means no observed crossing "
        "among supported levels. NA means no supported estimates.",
        "",
        f"| Sweep | AUROC below {limits['residual_auroc']:.2f} | P90 below {limits['residual_precision_90']:.2f} |",
        "|---|---|---|",
    ]
    for family, label in [
        ("resolution", "S1 clock"),
        ("resolution_S2", "S2 clock"),
        ("resolution_S3", "S3 clock"),
        ("resolution_S4", "S4 clock"),
        ("budget", "Session budget"),
        ("jitter", "Jitter"),
        ("missing", "Endpoint loss"),
        ("padding", "Padding"),
        ("speed", "Reply latency"),
        ("compaction", "Compaction"),
    ]:
        if family not in extrema:
            continue
        score = "gap" if family.startswith("resolution_") else "residual"
        values = []
        for key in ("auroc", "precision_90"):
            info = extrema[family][score + "_" + key]
            if info["worst"] is None:
                values.append("NA")
            else:
                values.append(
                    info["first_failure"] or ", ".join(info["failures"]) or "None"
                )
        lines.append("| " + " | ".join([label, *values]) + " |")
    lines += [
        "",
        "Padding uses known negative labels and targets derived from development data. "
        "Jitter perturbs timestamps. Endpoint loss drops a gap when either endpoint "
        "is missing. Speed groups reflect observed median reply latency, including idle "
        "time. Compaction splits the log at the first recorded marker. Delegation is "
        "unavailable from parent-only logs. Intervals condition on the realized perturbation.",
        "",
        "**Worst paired perturbations**",
        "",
        *HEADER,
    ]
    cells = {c["scenario"]: c for c in robust["cells"]}
    for key, title in (("residual_auroc", "AUROC"), ("residual_precision_90", "P90")):
        for name in extrema.get("pair", {}).get(key, {}).get("worst_ties", []):
            lines.append(row(cells[name], f"Lowest {title} · {name}", "residual"))
    return lines


def _perturbations(robust):
    if not robust or not robust.get("cells"):
        return ["No saved fresh perturbation estimates are available."]
    sensors = [
        c for c in robust["cells"] if c["family"] == "sensors" and c["level"] == "1ms"
    ]

    def score(c):
        return "residual" if c["sensor"] == "S1" else "gap"

    def lowest(key):
        return _lowest(
            {c["sensor"]: c["point"].get(score(c) + "_" + key) for c in sensors}
        )

    lines = [
        "#### Sensor comparison at 1 ms",
        "",
        "S1 uses the full-log residual. S2 proxies provider timing with the elapsed "
        "time since the preceding assistant event, where available. S3 sees tool calls "
        "and results, giving the same raw gap as S1. S4 lacks linked external events.",
        "",
        *HEADER,
        *(row(c, c["scenario"] + " " + score(c), score(c)) for c in sensors),
        "",
        f"Lowest supported AUROC at 1 ms was **{lowest('auroc')}**. "
        f"Lowest P90 was **{lowest('precision_90')}**.",
        "",
        *_boundaries(robust),
        "",
        "![Perturbation results](figures/robustness.png)",
        "",
        "<details><summary>All observed-data settings, support and intervals</summary>",
        "",
        *HEADER,
    ]
    for c in robust["cells"]:
        for name in ("gap", "residual"):
            if name + "_auroc" in c["point"]:
                lines.append(row(c, c["scenario"] + " " + name, name))
    return [*lines, "", "</details>"]


def replication(data):
    f = data["fresh"]
    if f is None:
        return [
            "No certified fresh timing, supervision, sensor or evasion estimates are available."
        ]
    p = f["primary"]
    lines = [*_coverage(f["provenance"], p), "", *HEADER]
    for label in ("primary", "refined"):
        for score in ("gap", "residual"):
            lines.append(row(f[label], label + " " + score, score))
    lines += ["", "| Registered check | Original | Refined |", "|---|---:|---:|"]
    for key in (
        "delta_precision_90",
        "label0_under_10",
        "label1_under_10",
        "original_s",
        "reply_q05_s",
        "reply_floor_s",
        "reply_floor_ratio",
        "reply_sample_s",
        "reply_sample_ratio",
    ):
        lines.append(f"| {key} | {metric(p, key)} | {metric(f['refined'], key)} |")
    lines += [
        "",
        "Point checks under the original rule. "
        + ", ".join(
            k + " " + {True: "met", False: "missed", None: "NA"}[v]
            for k, v in p["hypotheses"].items()
        )
        + ".",
    ]
    for section in (
        _strata(f),
        _logo(f),
        _frequency(f),
        _perturbations(data.get("robustness")),
    ):
        if section:
            lines += ["", *section]
    return lines


def supplement(data):
    check(data)
    stress = data["stress"]
    exposure = data["exposure"]
    lines = [
        "## Independent timing evidence",
        "",
        f"[Registered plan](https://github.com/Anandb71/interleave/commit/{data['registration']}) · "
        f"[Frozen method](https://github.com/Anandb71/interleave/commit/{data['freeze']}) · "
        "[All estimates and intervals](evidence.json) · [Interactive explorer](explorer.html)",
        "",
        f"These analyses require ≥{MIN_SESSIONS} represented sessions, ≥{MIN_POSITIVES} positive "
        f"gaps and both classes. The original timing and replay results above predate this rule. "
        "Treat them as exploratory. Their new evidence status is NA. Test replay remains stopped.",
        "",
        f"The original split has {exposure['dev']} dev and {exposure['original_test']} test "
        f"sessions. Of the {exposure['pilot_total']} pre-sprint sessions, the following "
        "were assigned to test by hash. "
        + ", ".join(exposure["piloted_test"])
        + f". The partial read was {exposure['partial_test']}.",
        "",
        f"Intervals use {DRAWS:,} whole-session bootstrap draws. We suppress synthetic cells "
        "with any undefined discrimination draws and retain the valid counts. "
        "P90, P80 and P60 are precisions at "
        "90%, 80% and 60% recall, including ties. Time multiples cover negative gaps.",
        "",
        "### Test-fresh",
        "",
        *replication(data),
        "",
        "### Synthetic failure map",
        "",
        f"Seed {stress['seed']} comes from the frozen commit. Simulations vary reply and agent "
        "times, delivery rate, length, clock resolution and padding. These are simulated "
        "deliveries. They provide no evidence of operator identity or intent.",
        "",
        "S1 uses the residual. S2 observes successive assistant responses. S3 observes tool "
        "event times. S4 observes sparse external events and changes the target to any "
        "delivery between successive visible events. Do not compare S4 as a per-call detector.",
        "",
        "![All synthetic failure cells](figures/stress.png)",
        "",
        "#### Same synthetic sessions, different padding and clocks",
        "",
        *HEADER,
    ]
    for c in stress["cells"]:
        if c["section"] == "cross" and c["sensor"] == "S1":
            lines.append(row(c, c["scenario"], "residual"))
    lines += ["", "#### Worst supported synthetic settings", "", *HEADER]
    for sensor, ranking in stress["worst"].items():
        for key, name in ranking.items():
            if name is None:
                continue
            r = next(
                c
                for c in stress["cells"]
                if c["sensor"] == sensor and c["scenario"] == name
            )
            lines.append(row(r, f"{sensor} minimum {key} · {name}", r["score"]))
    lines += [
        "",
        "The grid uses point cutoffs of 0.80 AUROC and 0.50 P90. "
        "The worst cells are descriptive minima. Their intervals do not correct for "
        "selection across settings. See the full data for every cell, including NA.",
        "",
        "<details><summary>All synthetic cases, support and intervals</summary>",
        "",
        *HEADER,
    ]
    for c in stress["cells"]:
        label = c["sensor"] + " · " + c["scenario"]
        if c["section"] == "joint":
            label += (
                f" · {c['law']}, {c['latency']}s scale, {c['step']}s step, "
                f"{c['chars']} chars, rate {c['rate']}, {c['length']} gaps, "
                f"{c['resolution']}s clock, {c['padding']}"
            )
        lines.append(row(c, label, c["score"]))
    lines += ["", "</details>", ""]
    return "\n".join(lines)


def render():
    from variant_report import update_results, markdown
    from robustness import plot
    import stress

    # The update routine seeks to the existing dev footer. It never loads timing rows.
    if not Path("variants_dev.json").exists():
        raise FileNotFoundError("Missing V1/V2/V3 dev comparison")
    saved = load()
    check(saved)
    if saved["robustness"]:
        plot(saved["robustness"])
    stress.plot(saved["stress"]["cells"])
    data = json.loads(Path("variants_dev.json").read_text(encoding="utf8"))
    update_results(markdown(data))


if __name__ == "__main__":
    render()
