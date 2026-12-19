"""Report the dev comparison separately from the frozen V1 checkpoint."""

from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path

from compare_metrics import compare
from dev_windows import CSV_DIGEST
from replay_metrics import predict
from source import CANARY
from variant_review import export

NAMES = {
    "v1": "V1 next call",
    "v2": "V2 objectives",
    "v3": "V3 novelty",
    "v2_strong": "V2 stronger twin",
}
START = "## Objective and novelty comparison on dev"
END = "<!-- End dev comparison -->"


def val(x, fmt=".3f"):
    return "NA" if x is None else format(x, fmt)


def ci(summary, key, fmt=".3f"):
    bounds = summary["ci95"][key]
    if summary["point"][key] is None or not bounds["valid"]:
        return "NA"
    return f"{val(summary['point'][key], fmt)} [{val(bounds['low'], fmt)}, {val(bounds['high'], fmt)}]"


def methods(group):
    yield "Timing residual", group["v1"], "residual"
    for variant, data in group.items():
        yield NAMES[variant], data, "surprise"
    for variant, data in group.items():
        yield NAMES[variant] + " + timing", data, "combined"


def table(group):
    lines = [
        "| Score | AUROC | P at 90% | P at 80% | P at 60% |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, data, score in methods(group):
        cells = [ci(data, score + "_auroc")] + [
            ci(data, f"{score}_precision_{r}", ".1%") for r in (90, 80, 60)
        ]
        lines.append("| " + " | ".join([name, *cells]) + " |")
    return lines


def tie_table(group):
    lines = [
        "| Score | Label 0 quartiles | Label 1 quartiles | Tied pairs across labels |",
        "|---|---:|---:|---:|",
    ]
    for name, data, score in methods(group):
        dist = data["distributions"][score]
        quantiles = [
            ", ".join(val(dist[k][q]) for q in ("q25", "median", "q75"))
            for k in ("0", "1")
        ]
        pair_count = dist["0"]["n"] * dist["1"]["n"]
        lines.append(
            f"| {name} | {quantiles[0]} | {quantiles[1]} | "
            f"{data['cross_label_ties'][score]:,} / {pair_count:,} |"
        )
    lines += [
        "",
        "| Replay score | Value | Label 0 count | Label 1 count |",
        "|---|---:|---:|---:|",
    ]
    for v, data in group.items():
        dist = data["distributions"]["surprise"]
        neg, pos = [dict(dist[k]["frequencies"]) for k in ("0", "1")]
        for x in sorted(set(neg) | set(pos)):
            lines.append(
                f"| {NAMES[v]} | {x:.3f} | {neg.get(x, 0)} | {pos.get(x, 0)} |"
            )
    return lines


def markdown(result):
    analyses = result["analysis"]
    primary = analyses["all"]["label_v2"]
    counts = primary["v1"]["counts"]
    plan = result["plan"]
    typed = analyses["typed_ahead"]
    src = result["source_audit"]
    lines = [
        START,
        "",
        f"Same {counts['rows']} V1 calls across {counts['sessions_with_rows']} represented sessions. "
        f"The refined rule gives {counts['label1']} positives and {counts['label0']} controls. "
        f"Of the outcome windows, {result['full_windows']} have three calls and "
        f"{counts['rows'] - result['full_windows']} end early. No session boundary was crossed.",
        "",
        f"Brackets show 95% intervals from {primary['v1']['draws']:,} whole-session resamples. "
        "Ties enter together. Precision reflects the sampled class balance. "
        "Combined logistic scores are fitted and evaluated on dev.",
        "",
        *table(primary),
        "",
        f"The best standalone new replay AUROC was {result['best_auroc']:.4f}. "
        + ("It reached" if result["go"] else "It missed")
        + f" the {result['gate']:.2f} dev gate. No test replay ran.",
        "",
        "### Distribution by refined label",
        "",
        "Quartiles are the 25th, 50th and 75th percentiles. A tied pair has one call of each label with equal scores.",
        "",
        *tie_table(primary),
        "",
        "![Distribution by label](figures/replay_scores.png)",
        "",
        "### Typed-ahead messages",
        "",
        f"{typed['n']} known typed-ahead positives from {typed['sessions']} sessions. "
        f"Queue lag is unknown for {result['unknown_lag']} positive calls. "
        "The typed-only slice has no negatives, so only sensitivity is defined there. "
        f"The additional comparison uses {typed['negatives']} sampled controls from those sessions.",
        "",
        "| Score | Cutoff at 90% dev recall | Typed hits | Sensitivity | Matched AUROC | P at 90% | P at 80% | P at 60% |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant, v in typed["variants"].items():
        data = typed["comparison"][variant]
        at = v["ci95"]
        rate = val(v["sensitivity"], ".1%")
        if at["valid"]:
            rate += f" [{at['low']:.1%}, {at['high']:.1%}]"
        cells = [
            NAMES[variant],
            val(v["threshold"]),
            f"{v['hits']} / {typed['n']}",
            rate,
            ci(data, "surprise_auroc"),
        ] + [ci(data, f"surprise_precision_{r}", ".1%") for r in (90, 80, 60)]
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "### V3 source audit",
        "",
        f"Of {src['decisions']} ratings, {src['none']} cited no source, {src['unexplained']} were unexplained "
        f"and {src['tool_result']} cited tool results. "
        f"{src['verified']} cited snippets were exact substrings of a visible tool result. "
        f"{src['unverified']} were unverified. Ratings were preserved.",
        "",
        "### Sensitivity to prior exposure and labels",
    ]
    for scope, rule, title in (
        ("all", "label", "Original label, all dev"),
        ("never", "label_v2", "Refined label, never piloted"),
        ("never", "label", "Original label, never piloted"),
    ):
        group = analyses[scope][rule]
        c = group["v1"]["counts"]
        lines += [
            "",
            f"#### {title}",
            "",
            f"{c['label1']} positives and {c['label0']} controls from "
            f"{c['sessions_with_rows']} sessions with sampled calls.",
            "",
            *table(group),
        ]
    lines += [
        "",
        "### Inference cost",
        "",
        f"V2 and V3 used {plan['model']}. "
        f"New cost USD {result['new_cost_usd']:.7f}. "
        f"Cumulative cost USD {result['total_cost_usd']:.7f} including V1.",
    ]
    if not plan["run_strong"]:
        lines += [
            "",
            f"The {plan['strong']} input estimate alone was USD {plan['strong_input_usd']:.2f} "
            f"for {plan['forecast_input_tokens']:,} estimated tokens before caching. "
            "The stronger-twin run exceeded the USD 5 forecast budget and was skipped.",
        ]
    lines += [
        "",
        "[Paired scores](variants_dev.csv) · [Intervals, distributions and model fits](variants_dev.json)",
    ]
    if Path("evidence.json").exists():
        from challenge import load
        from evidence_report import supplement

        lines.extend(["", supplement(load())])
    lines.append(END)
    return "\n".join(lines) + "\n"


def update_results(section):
    """Only replace the dev appendix at EOF. Leave all earlier results untouched."""
    path = Path("RESULTS.md")
    # Store the size of the generated footer, so a rerun need not read
    # any earlier parts of the report.
    prefix = b"<!-- dev-section-bytes "
    tail = prefix + b"0000000000 -->\n"
    data = ("\n" + section).encode("utf8")
    with path.open("r+b") as f:
        size = f.seek(0, 2)
        if size >= len(tail):
            f.seek(-len(tail), 2)
            last = f.read()
            if last.startswith(prefix):
                n = int(last[len(prefix) : len(prefix) + 10])
                if n > size - len(tail):
                    raise RuntimeError("Invalid dev appendix length")
                offset = size - len(tail) - n
                f.seek(offset)
                if not f.read(n).startswith(("\n" + START).encode()):
                    raise RuntimeError("Dev appendix boundary changed")
                f.seek(offset)
        f.write(data + prefix + f"{len(data):010d} -->\n".encode())
        f.truncate()


def score_rows(batch, primary, variants):
    out = []
    for r in batch:
        row = {
            k: r[k]
            for k in (
                "session_id",
                "call_index",
                "label",
                "label_v2",
                "typed_ahead_v2",
                "piloted",
                "partially_read",
                "residual",
                "v1",
                *variants,
            )
        }
        row["window_calls"] = len(r["window"])
        for v in variants:
            for i, s in enumerate(r[v + "_samples"], 1):
                row[f"{v}_{i}"] = s["rating"] if v == "v3" else s["verdict"]
                if v == "v3":
                    row[f"source_{i}"] = s["source"]
                    row[f"verified_{i}"] = s["quote_verified"]
        out.append(row)
    for v, stats in primary.items():
        x = [dict(residual=r["residual"], surprise=r[v]) for r in out]
        for row, p in zip(out, predict(stats["logistic"], x), strict=True):
            row["combined_" + v] = float(p)
    return out


def report(batch, ids, variants, plan, accounting, directory, cfg):
    scores = ["v1", *variants]
    result = compare(batch, ids, scores, seed=cfg["seed"])
    primary = result["all"]["label_v2"]
    baseline = json.loads(Path("replay_dev.json").read_text(encoding="utf8"))
    if primary["v1"]["point"] != baseline["all"]["label_v2"]["point"]:
        raise RuntimeError("Frozen V1 dev estimates changed")
    best = max(primary[v]["point"]["surprise_auroc"] for v in variants)
    decisions = [sample for row in batch for sample in row["v3_samples"]]
    source = Counter(s["source"] for s in decisions)
    new = sum(
        Decimal(str(stat["cost_usd"]))
        for key, stat in accounting.items()
        if key != "baseline"
    )
    reviews = {}
    for v in variants:
        chosen = export(v, batch, directory, seed=cfg["seed"])
        reviews[v] = {
            str(y): dict(
                sorted(
                    Counter(r["score"] for r in chosen if r["label_v2"] == y).items()
                )
            )
            for y in (0, 1)
        }
    payload = dict(
        canary=CANARY,
        split="dev",
        registration="10132b7",
        baseline_sha256=CSV_DIGEST,
        plan=plan,
        analysis=result,
        accounting=accounting,
        new_cost_usd=float(new),
        total_cost_usd=float(new + Decimal(str(baseline["cost_usd"]))),
        gate=0.75,
        best_auroc=best,
        go=best >= 0.75,
        unknown_lag=sum(
            r["label_v2"] == 1 and r["typed_ahead_v2"] is None for r in batch
        ),
        full_windows=sum(len(r["window"]) == 3 for r in batch),
        review_counts=reviews,
        source_audit=dict(
            decisions=len(decisions),
            none=source["none"],
            unexplained=source["unexplained"],
            tool_result=source["tool_result"],
            verified=sum(s["quote_verified"] is True for s in decisions),
            unverified=sum(s["quote_verified"] is False for s in decisions),
        ),
    )
    records = score_rows(batch, primary, variants)
    with Path("variants_dev.csv").open("w", encoding="utf8", newline="") as f:
        f.write("# " + CANARY + "\n")
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    Path("variants_dev.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    from variant_plot import plot

    plot(batch, scores)
    section = markdown(payload)
    update_results(section)
    print(section.split("### Distribution")[0])
