"""Execute only the registered dev checkpoint. No full or test replay entry point."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import getpass
import json
import os
from pathlib import Path
import sys
import time
import tomllib

from cohort import flags, never
from estimate import estimate
from provider import Provider, RequestRejected
from replay_metrics import evaluate
from replay_sample import gate, priority
from source import CANARY
from study import write_csv, digest
from review import render
from surprise import score, sanitized, compact

TITLE = "## Blind replay dev checkpoint"
OUT = Path("replay_dev.json")
REVIEW = Path(".cache/replay/judge_review.jsonl")


def run_one(item, provider, cfg):
    r, history, actual = item
    for attempt in range(7):
        try:
            return score(history, actual, provider, cfg)
        except RequestRejected as e:
            if e.status != 429 or attempt == 6:
                raise
            # Never retry ambiguous responses. Only explicit rate rejections.
            if any(
                "insufficient_quota" in f.read_text(encoding="utf8")
                for f in provider.directory.glob("*.response.json")
                if f.stat().st_size < 4096
            ):
                raise RuntimeError("OpenAI quota insufficient for replay") from None
            time.sleep(min(60, 4 * 2**attempt))


def infer(batch, provider, cfg):
    # Validate the API/model and judge contract on the first real pair.
    answers = [None] * len(batch)
    answers[0] = run_one(batch[0], provider, cfg)
    print(
        f"First pair complete. Cumulative API cost USD {provider.spent_usd:.6f}",
        flush=True,
    )
    with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
        pending = {
            pool.submit(run_one, batch[i], provider, cfg): i
            for i in range(1, len(batch))
        }
        try:
            for n, future in enumerate(as_completed(pending), 2):
                answers[pending[future]] = future.result()
                if n % 10 == 0 or n == len(batch):
                    print(
                        f"Dev pairs {n}/{len(batch)}. Cumulative API cost USD {provider.spent_usd:.6f}",
                        flush=True,
                    )
        finally:
            for f in pending:
                f.cancel()
    return answers


def materialize(batch, answers, fit, cfg):
    rows, decisions = [], []
    for (r, _, actual), a in zip(batch, answers, strict=True):
        identity = dict(session_id=r.session_id, call_index=r.call_index)
        # Keep the precise redacted evidence seen by the judge. Masking
        # inside escaped source text can make nested JSON non-parseable.
        evidence = sanitized(compact(actual))
        try:
            shown = json.loads(evidence)
            raw_display = False
        except json.JSONDecodeError:
            shown = {"tool": actual["tool"], "input": evidence}
            raw_display = True
        rows.append(
            dict(
                **identity,
                **flags(r.session_id),
                label=r.label,
                label_v2=r.label_v2,
                typed_ahead_v2=r.typed_ahead_v2,
                residual=r.gap_s - (fit["a"] + fit["b"] * r.input_chars),
                surprise=a["surprise"],
                matches=a["matches"],
                masked_text_fallback=int(raw_display),
            )
        )
        for j, proposal in enumerate(a["forecasts"]):
            record = dict(
                canary=CANARY,
                **identity,
                sample=j + 1,
                actual=shown,
                prediction=proposal,
                judge_match=a["votes"][j],
                match=a["decisions"][j],
                human_match=None,
            )
            key = priority(cfg["seed"], "review", r.session_id, f"{r.call_index}|{j}")
            decisions.append((key, record))
    return rows, [d for _, d in sorted(decisions)[:40]]


def markdown(report):
    data = report["all"]["label_v2"]
    auroc = data["point"]["surprise_auroc"]
    n = data["counts"]
    lines = [
        TITLE,
        "",
        f"Dev only. {n['rows']} calls from {n['sessions_with_rows']} sessions, "
        f"including {n['label1']} refined positives and {n['label0']} controls. "
        "Precision reflects this sampled prevalence. Brackets give 95% session bootstrap intervals.",
        "",
        "| Cohort | Label | Score | AUROC | P at 90% | P at 80% | P at 60% |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for cohort in ("all", "never"):
        for rule in ("label_v2", "label"):
            s = report[cohort][rule]
            for method in ("surprise", "residual", "combined"):

                def fmt(metric, style):
                    k = method + "_" + metric
                    ci = s["ci95"][k]
                    if s["point"][k] is None or not ci["valid"]:
                        return "NA"
                    return f"{s['point'][k]:{style}} [{ci['low']:{style}}, {ci['high']:{style}}]"

                vals = [fmt("auroc", ".3f")] + [
                    fmt("precision_" + str(t), ".1%") for t in (90, 80, 60)
                ]
                lines.append("| " + " | ".join([cohort, rule, method, *vals]) + " |")
    smaller = report["never"]["label_v2"]["counts"]
    delta = data["point"]["delta_precision_90"]
    ci = data["ci95"]["delta_precision_90"]
    ties = report["zero_matches"]
    lines += [
        "",
        f"Zero matches occurred for {ties['positive']} of {n['label1']} refined positives "
        f"and {ties['negative']} of {n['label0']} controls. The highest surprise score "
        f"therefore reached {data['point']['surprise_recall_90']:.1%} recall at the 90% target.",
        "",
        f"Combined minus residual precision at the 90% target was {100 * delta:+.2f} "
        f"percentage points [{100 * ci['low']:+.2f}, {100 * ci['high']:+.2f}].",
        "",
        f"The never-piloted dev subset includes {smaller['label1']} positives and "
        f"{smaller['label0']} negatives across {smaller['sessions_with_rows']} sessions with sampled rows.",
        f"After masking, {report['masked_text_fallback']} actual calls required plain-text display "
        "because the redacted JSON could not be parsed. All were retained.",
        "",
        f"Surprise AUROC {auroc:.4f}. "
        + ("Below the 0.60 gate." if auroc < 0.6 else "Reached the 0.60 gate.")
        + " Stopped for review. No test replay.",
        "",
        f"Recorded model cost USD {report['cost_usd']:.6f}. "
        "The combined model was fitted and evaluated on dev. These estimates are exploratory.",
    ]
    return "\n".join(lines) + "\n"


def report_results(report):
    path = Path("RESULTS.md")
    timing = path.read_text(encoding="utf8").partition(TITLE)[0].rstrip()
    path.write_text(timing + "\n\n" + markdown(report), encoding="utf8", newline="\n")


def main():
    cfg = tomllib.loads(Path("replay.toml").read_text(encoding="utf8"))
    if (cfg["samples"], cfg["temperature"], cfg["gate_groups"], cfg["seed"]) != (
        5,
        1,
        50,
        20261214,
    ):
        raise ValueError("Unregistered dev gate settings")
    batch, audit, fit = gate(cfg)
    budget = estimate(batch, cfg)
    print("Dev plan", budget, flush=True)
    api = Provider(cfg)
    if "--prompt-key" in sys.argv:
        if not sys.stdin.isatty():
            raise RuntimeError("Use an interactive console for a temporary API key")
        os.environ["OPENAI_API_KEY"] = getpass.getpass(
            "OpenAI key for this process only: "
        )
    try:
        answers = infer(batch, api, cfg)
    finally:
        print(
            f"Ledger USD {api.spent_usd:.6f} confirmed, {api.reserved_usd:.6f} including pending reservations",
            flush=True,
        )
    rows, review = materialize(batch, answers, fit, cfg)
    report = dict(
        canary=CANARY,
        split="dev",
        plan=budget,
        config=cfg,
        eligibility=audit,
        zero_matches={
            name: sum(r["label_v2"] == y and r["matches"] == 0 for r in rows)
            for y, name in enumerate(("negative", "positive"))
        },
        masked_text_fallback=sum(r["masked_text_fallback"] for r in rows),
        timing_sha256=digest("rows.csv"),
        cost_usd=api.spent_usd,
        reserved_usd=api.reserved_usd,
    )
    for cohort in ("all", "never"):
        ids = [s for s in audit if cohort == "all" or never(s)]
        report[cohort] = {}
        for rule in ("label_v2", "label"):
            samples = [dict(x, y=x[rule]) for x in rows if x["session_id"] in ids]
            report[cohort][rule] = evaluate(
                samples, samples, sessions=ids, seed=cfg["seed"]
            )
    report["decision"] = (
        "no_go"
        if report["all"]["label_v2"]["point"]["surprise_auroc"] < 0.6
        else "await_review"
    )
    write_csv("replay_dev.csv", rows)
    REVIEW.parent.mkdir(exist_ok=True, parents=True)
    # Keep any manually filled judgements across cache-only rebuilds.
    review_path = REVIEW
    if review_path.exists():
        old = [
            json.loads(line)
            for line in review_path.read_text(encoding="utf8").splitlines()
        ]
        if [dict(x, human_match=None) for x in old] != review:
            raise RuntimeError(
                "Review sample changed. Preserve earlier annotations before rebuilding."
            )
    else:
        review_path.write_text(
            "".join(json.dumps(d) + "\n" for d in review), encoding="utf8", newline="\n"
        )
    render(REVIEW.with_suffix(".html"), review)
    OUT.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    report_results(report)
    print(markdown(report))


if __name__ == "__main__":
    main()
