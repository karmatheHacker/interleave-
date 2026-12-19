"""Regenerate all derived timing artifacts in preregistered order."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from metrics import DRAWS, SEEDS, analyze, decisions
from source import CANARY, DATASET, REVISION, inventory
from traces import parse
from cohort import flags
from timing_sensitivity import robustness
from registration import verify_plan


def write_csv(path, records):
    with Path(path).open("w", newline="", encoding="utf-8") as out:
        out.write(f"# {CANARY}\n")
        writer = csv.DictWriter(out, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def digest(name):
    return hashlib.sha256(Path(name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main():
    plan_hash = verify_plan("10132b7")
    groups, splits = inventory()
    report = dict(
        canary=CANARY,
        dataset=DATASET,
        revision=REVISION,
        prereg_sha256=plan_hash,
        source_manifest_sha256=digest("sources.json"),
        bootstrap_draws=DRAWS,
        seeds=SEEDS,
        split_ids=splits,
        audit={},
    )
    rows, sessions = [], []
    by_split = {}
    model = None
    for split in ("dev", "test"):
        print(f"Parsing {split} ({len(splits[split])} sessions)")
        subset = {}
        for sid in splits[split]:
            subset[sid], audit = parse(groups[sid], sid, split)
            report["audit"][sid] = dict(files=[p.name for p in groups[sid]], **audit)
            rows.extend(subset[sid])
        print(f"Analyzing {split}, {DRAWS} session bootstraps")
        summary, table, model = analyze(subset, split, model)
        for field in ("notification_messages", "notification_only_gaps"):
            summary["counts"][field] = sum(
                report["audit"][sid].get(field, 0) for sid in subset
            )
        report[split] = summary
        by_split[split] = subset
        for item in table:
            sid = item["session_id"]
            item.update(flags(sid))
            item["label1_v2"] = sum(r.label_v2 == 1 for r in subset[sid])
        sessions.extend(table)
        print(split, summary["counts"])
    report["dev_fit"] = asdict(model)
    report["hypotheses"] = decisions(report["test"]["point"])
    report["sensitivity"] = robustness(by_split, model)
    write_csv("rows.csv", [asdict(row) | flags(row.session_id) for row in rows])
    write_csv("sessions.csv", sessions)
    report["rows_sha256"] = digest("rows.csv")
    report["sessions_sha256"] = digest("sessions.csv")
    Path("results.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    from display_results import render

    render(json.loads(Path("results.json").read_text(encoding="utf-8")), rows, model)
    if Path("replay_dev.json").is_file():
        existing = json.loads(Path("replay_dev.json").read_text(encoding="utf-8"))
        if existing.get("timing_sha256") == report["rows_sha256"]:
            from replay import report_results

            report_results(existing)
            if Path("variants_dev.json").is_file():
                from variant_report import markdown, update_results

                comparison = json.loads(
                    Path("variants_dev.json").read_text(encoding="utf8")
                )
                if comparison["baseline_sha256"] == digest("replay_dev.csv"):
                    update_results(markdown(comparison))
    print(Path("RESULTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
