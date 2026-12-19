"""Forecast and score a pre-registered message intervention. No tools or raw log exports."""

from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
from statistics import median
import time
import tomllib

from challenge import write
from content_view import sample, pilot, batch, rank, redact
from content_stats import analyze, classify, markdown
from job_results import section
from provider import Provider, RequestRejected
from registration import verify_plan
from source import CANARY
from surprise import compact
from variant_models import GUARD, OBJECTIVES, VERDICTS, judge, query

REG = "df22324a2fc1b8fe7a5512825b3e042804ea915e"
CACHE = Path(".cache/content")
OUT = Path("message_content.json")
SCALE = {"yes": 2, "partly": 1, "no": 0}


def forecast(case, branch):
    history = list(case["prefix"])
    if branch in ("A", "C"):
        if case["actual"] is None:
            raise ValueError("No focal delivery")
        history.append(
            {"role": "user", "content": case["actual"] if branch == "A" else "continue"}
        )
    elif branch != "control" or case["actual"] is not None:
        raise ValueError("Control must be a negative")
    return (
        GUARD
        + (
            "Predict the next objectives of the coding agent given its conversation so far. "
            "List up to 5 objectives the agent will pursue next, most likely first, one line each, "
            "or 'finish and wait' if done. Be specific about the immediate purpose, avoiding generic "
            "possibilities. Never quote credentials, names, paths or personal details. "
            "Return an objectives array with one short string per line. Conversation follows.\n"
        )
        + compact(history)
    )


def ask(api, prompt, model, n, length, schema):
    for delay in (2, 5, 12, 24, 50, None):
        try:
            return query(api, prompt, model, n, length, schema)
        except RequestRejected as e:
            if e.status != 429 or delay is None:
                raise
            time.sleep(delay)


def predict(api, model, case, branch):
    outcomes = ask(api, forecast(case, branch), model, 3, 400, OBJECTIVES)
    lists = [x["objectives"] for x in outcomes]
    if not all(
        1 <= len(x) <= 5 and all(isinstance(v, str) and v.strip() for v in x)
        for x in lists
    ):
        raise ValueError("Incomplete objective list")
    lists = [[redact(v) for v in seq] for seq in lists]
    [grades] = ask(api, judge(lists, case["window"]), model, 1, 96, VERDICTS)
    verdicts = [grades[f"list_{i}"] for i in range(1, 4)]
    return sum(SCALE[v] for v in verdicts), lists, verdicts


def score(api, model, entries, workers):
    def one(entry):
        u, case, negative = entry
        record = dict(
            id=u.key,
            session=rank("session", u.sid, 0),
            split=u.split,
            lag=case["lag"],
            residual=case["residual"],
            messages=case["count"],
            window=len(case["window"]),
            control=None,
        )
        private = []
        for branch, view in [("A", case), ("C", case), ("control", negative)]:
            if view is None:
                continue
            value, lists, verdicts = predict(api, model, view, branch)
            record[branch.lower()] = value
            for i, (seq, v) in enumerate(zip(lists, verdicts, strict=True)):
                private.append(
                    dict(
                        key=rank("review-" + branch, u.key, i),
                        unit=u.key[:12],
                        branch=branch,
                        sample=i + 1,
                        objectives=compact(seq),
                        observed_calls=compact(view["window"]),
                        judgment=v,
                        hand_rating="",
                    )
                )
        record["category"] = classify(record["a"], record["c"])
        example = dict(
            key=rank("example", u.key, 0),
            unit=u.key[:12],
            category=record["category"],
            message=case["actual"][:300],
            observed_calls=compact(case["window"]),
            p_A=record["a"] / 6,
            p_C=record["c"] / 6,
        )
        return record, private, example

    # A rejected request must stop scheduling more cases. The provider locks the ledger.
    pool = ThreadPoolExecutor(max_workers=workers)
    completed = []
    try:
        for result in pool.map(one, entries):
            completed.append(result)
            if len(completed) % 10 == 0 or len(completed) == len(entries):
                print(
                    f"{len(completed)}/{len(entries)} pairs. Job 2 billed USD {api.spent_usd:.8f}",
                    flush=True,
                )
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return completed


def calibration(rows, model):
    if len(rows) != 60 or any(
        r["split"] != "dev" or r["control"] is None for r in rows
    ):
        raise ValueError("Gate requires 60 complete paired dev cases")
    grades = {k: median(r[k] for r in rows) / 6 for k in ("a", "c", "control")}
    return dict(
        model=model,
        positives=len(rows),
        controls=len(rows),
        medians=grades,
        passed=min(grades["a"], grades["control"]) >= 0.5,
    )


def private_export(completed, folder=CACHE):
    folder.mkdir(exist_ok=True, parents=True)

    def save(name, items):
        with (folder / name).open("w", encoding="utf8", newline="") as f:
            f.write("# " + CANARY + "\n")
            out = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
            out.writeheader()
            for entry in items:
                out.writerow(
                    {
                        k: (
                            "'" + v
                            if isinstance(v, str)
                            and v.lstrip().startswith(("=", "+", "-", "@"))
                            else v
                        )
                        for k, v in entry.items()
                    }
                )

    choices = sorted(
        (j for _, reviews, _ in completed for j in reviews), key=lambda x: x["key"]
    )
    save("judge40.csv", choices[:40])
    return min(40, len(choices))


def save_examples(completed, folder=CACHE):
    examples = []
    counts = {}
    for label in ("steering", "go-ahead only", "unclear"):
        matches = sorted(
            [e for _, _, e in completed if e["category"] == label],
            key=lambda x: x["key"],
        )[:10]
        counts[label] = len(matches)
        examples.extend(matches)
    write(dict(canary=CANARY, examples=examples), folder / "examples.json")
    return counts


def experiment(api, cfg):
    units, archive = sample()
    initial = pilot(units)
    subset = batch(initial, archive, dev_only=True)
    pilots = []
    for idx, model in enumerate((cfg["fast"], cfg["strong"])):
        print("Running registered dev pilot", model, flush=True)
        complete = score(api, model, subset, cfg["workers"])
        stats = calibration([row for row, _, _ in complete], model)
        pilots.append(stats)
        print("Pilot", json.dumps(stats), flush=True)
        progress = dict(
            canary=CANARY,
            registration=REG,
            pilots=pilots,
            cap=cfg["cap_usd"],
            charged=api.spent_usd,
            reserved_including_charges=api.reserved_usd,
        )
        write(progress, CACHE / "pilot.json")
        progress["reviews"] = private_export(complete)
        if idx:
            progress["status"] = "Stopped after the stronger pilot"
            break
        if stats["passed"]:
            selected = {u.key for u in initial}
            rest = [u for u in units if u.key not in selected]
            complete.extend(
                score(api, model, batch(rest, archive, dev_only=False), cfg["workers"])
            )
            rows = [r for r, _, _ in complete]
            if len(rows) != len(units) or {r["id"] for r in rows} != {
                u.key for u in units
            }:
                raise ValueError("Unit coverage mismatch")
            progress.update(
                status="All units scored",
                analysis=analyze(rows),
                examples=save_examples(complete),
                reviews=private_export(complete),
                multi=sum(r["messages"] > 1 for r in rows),
                short=sum(r["window"] < 3 for r in rows),
                units=rows,
            )
            break
    progress.update(charged=api.spent_usd, reserved_including_charges=api.reserved_usd)
    write(progress, OUT)
    return progress


def report(data):
    lines = [
        "## Message content versus continue",
        "",
        "Trace Commons only. V1–V3 remain stopped on dev.",
        "The pilot used one same-session control per positive. Scores are means of three judged forecasts.",
        "",
        "| Model | Dev positives / controls | Median A | Median C | Median control | Gate |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for p in data["pilots"]:
        m = p["medians"]
        lines.append(
            f"| {p['model']} | {p['positives']} / {p['controls']} | {m['a']:.3f} | {m['c']:.3f} | {m['control']:.3f} | {'Pass' if p['passed'] else 'Fail'} |"
        )
    lines += [
        "",
        f"{data['status']}. Model charges USD {data['charged']:.8f} of USD {data['cap']:.2f}. "
        f"The local hand-check export contains {data['reviews']} decisions.",
    ]
    if "analysis" in data:
        lines += [
            "",
            markdown(data["analysis"]),
            "",
            f"{data['multi']} gaps contained multiple qualifying messages. Only the first was used. "
            f"{data['short']} windows contained fewer than three calls. The pilot is included once. "
            "These categories describe forecast agreement with observed actions. They cannot establish how the original agent would have behaved.",
            "",
            "Private redacted examples saved locally. "
            + ", ".join(f"{k} ({v})" for k, v in data["examples"].items())
            + ".",
        ]
    return "\n".join(lines)


def verify_saved(result):
    """Recompute from cached numeric decisions without opening a log or using an API."""
    if result["registration"] != REG or result["canary"] != CANARY:
        raise ValueError("Unexpected experiment")
    if (
        not 0
        <= result["charged"]
        <= result["reserved_including_charges"]
        <= result["cap"]
        <= 15
    ):
        raise ValueError("Content ledger totals violate the registered cap")
    gates = result["pilots"]
    if "units" not in result:
        if len(gates) != 2 or gates[0]["passed"] or "analysis" in result:
            raise ValueError("Incorrect pilot stopping decision")
        return
    if len(gates) != 1 or not gates[0]["passed"]:
        raise ValueError("Full analysis requires a passing first pilot")
    rows = result["units"]
    ids = {r["id"] for r in rows}
    if len(ids) != len(rows) or calibration(rows[:60], gates[0]["model"]) != gates[0]:
        raise ValueError("Repeated unit or invalid pilot")
    if any(classify(r["a"], r["c"]) != r["category"] for r in rows):
        raise ValueError("Unrecognized category")
    if analyze(rows) != result["analysis"]:
        raise ValueError("Session-bootstrap aggregate mismatch")


def main():
    verify_plan(REG)
    cfg = tomllib.loads(Path("content.toml").read_text())
    if not 0 < cfg["cap_usd"] <= 15:
        raise ValueError("The message-content ceiling is USD 15")
    if OUT.exists():
        result = json.loads(OUT.read_text(encoding="utf8"))
    else:
        api = Provider(cfg, CACHE)
        result = experiment(api, cfg)
    verify_saved(result)
    text = report(result)
    section("message-content", text)
    print(text)


if __name__ == "__main__":
    main()
