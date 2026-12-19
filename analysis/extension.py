"""Frozen independent extension, sealed worker audit and aggregate-only rendering."""

import json
from pathlib import Path

import controls
import coverage_audit
import external
import switch_study
from challenge import write
from registration import verify_plan
from source import CANARY

REGISTRATION = "f6f1a763f1daf70935444c3150584388bd327d98"
FREEZE = "36cca14fefd1ea75d8d4c92026e147ec8be65270"
OUTPUT = Path("extension.json")
CORRECTION = "6f99892e42bb74dfb9ff95509d81c1981049087d"
SECOND = "7ffdc2ea631cc5ffd41104776a43cfd95808d802"


def validate(d):
    verify_plan(REGISTRATION)
    seed = int(FREEZE[:8], 16)
    if (d["canary"], d["registration"], d["freeze"], d["seed"]) != (
        CANARY,
        REGISTRATION,
        FREEZE,
        seed,
    ):
        raise ValueError("Extension provenance mismatch")
    for k in ("external", "controls", "switch"):
        if d[k]["canary"] != CANARY or d[k]["seed"] != seed:
            raise ValueError("Missing canary or seed mismatch")
    b = d["external"]
    counts, table = b["counts"], b["measurement"]
    if (
        b["revision"] != external.REVISION
        or b["shards"] != list(external.SHARDS)
        or counts["selected_prs"]
        != min(external.TARGET, counts["eligible_repositories"])
        or counts["selected_prs"] != table["sessions"]
        or counts["committed"] != table["sessions"] + table["gaps"]
    ):
        raise ValueError("Inconsistent external evidence")
    if (
        d["provider"]["sessions"] != len(coverage_audit.dev_ids())
        or len(d["harnesses"]) != 4
    ):
        raise ValueError("Coverage audit incomplete")
    controls.check(d["controls"])
    if "external_followup" in d:
        q = d["external_followup"]
        c, t = q["counts"], q["measurement"]
        if (
            q["canary"] != CANARY
            or q["registration"] != CORRECTION
            or q["freeze"] != SECOND
            or q["seed"] != int(SECOND[:8], 16)
            or q["revision"] != external.REVISION
            or q["shards"] != list(external.SHARDS)
            or c["excluded_repositories"] != counts["selected_prs"]
            or c["eligible_repositories"] + c["excluded_repositories"]
            != counts["eligible_repositories"]
            or t["sessions"] != c["selected_prs"]
            or t["sessions"] != min(external.TARGET, c["eligible_repositories"])
            or c["committed"] != t["sessions"] + t["gaps"]
        ):
            raise ValueError("Follow-up provenance or cohort mismatch")
    switches = d["switch"]
    if not (
        switches["synthetic"]
        and switches["pairs"] == switch_study.PAIRS
        and len(switches["curve"]) == 3
        and sum(c["primary"] for c in switches["curve"]) == 1
    ):
        raise ValueError("Splice sweep incomplete")

    def inspect(o):
        if isinstance(o, list):
            for child in o:
                inspect(child)
        if not isinstance(o, dict):
            return
        if "point" in o:
            if o["point"].keys() != o["ci95"].keys():
                raise ValueError("Missing extension interval")
            for name, v in o["point"].items():
                ci = o["ci95"][name]
                if v is not None and not (
                    o["sessions"] >= 30
                    and 50 <= o["positives"] < o["gaps"]
                    and ci["valid"] == 1000
                    and ci["low"] <= ci["high"]
                ):
                    raise ValueError("Unsupported extension metric " + name)
        for child in o.values():
            inspect(child)

    inspect(d)


def load():
    d = json.loads(OUTPUT.read_text(encoding="utf8"))
    validate(d)
    return d


def supplement(d):
    return "\n\n".join(
        [
            "## Additional evidence",
            f"[Protocol](https://github.com/Anandb71/interleave/commit/{REGISTRATION}) · "
            f"[Method](https://github.com/Anandb71/interleave/commit/{FREEZE}) · "
            f"[Saved aggregates](extension.json) · Seed {d['seed']}",
            external.markdown(d["external"]),
            *(
                [
                    external.markdown(d["external_followup"]),
                    f"[Correction](https://github.com/Anandb71/interleave/commit/{CORRECTION}) · "
                    f"[Method](https://github.com/Anandb71/interleave/commit/{SECOND})",
                ]
                if "external_followup" in d
                else []
            ),
            coverage_audit.markdown(d),
            controls.markdown(d["controls"]),
            switch_study.markdown(d["switch"]),
        ]
    )


def simulate(seed):
    dev = json.loads(Path("results.json").read_text(encoding="utf8"))["dev"]
    s = switch_study.run(seed, dev)
    c, records = controls.run(seed)
    return s, c, records


def followup():
    d = load()
    if "external_followup" in d:
        print("Follow-up already saved.")
        return
    cache = Path(".cache/extension")
    cache.mkdir(exist_ok=True, parents=True)
    receipt = cache / "followup_start.json"
    saved = cache / "followup.json"
    seed = int(SECOND[:8], 16)
    if not saved.is_file():
        with receipt.open("x", encoding="utf8") as f:
            json.dump(dict(canary=CANARY, freeze=SECOND), f)
        q = external.run(seed, exclude_seed=d["seed"])
        q.update(registration=CORRECTION, freeze=SECOND)
        write(q, saved)
    d["external_followup"] = json.loads(saved.read_text(encoding="utf8"))
    validate(d)
    write(d, OUTPUT)
    print("Saved disjoint follow-up.")


def main(reproduce=False):
    verify_plan(REGISTRATION)
    seed = int(FREEZE[:8], 16)
    if reproduce:
        d = load()
        s, c, records = simulate(seed)
        if (
            d["switch"] != s
            or d["controls"] != c
            or controls.OUTPUT.read_bytes() != records
        ):
            raise ValueError("Synthetic reproduction differs")
        print("Exact match for sealed cases and switch estimates.")
        return
    if OUTPUT.exists():
        load()
        print("Checked the completed extension. No new evaluation.")
        return
    s, c, records = simulate(seed)
    audit = coverage_audit.audit(seed)
    cache = Path(".cache/extension")
    cache.mkdir(exist_ok=True, parents=True)
    receipt = cache / "start.json"
    saved = cache / "external.json"
    if not saved.is_file():
        with receipt.open("x", encoding="utf8") as f:
            json.dump(dict(canary=CANARY, freeze=FREEZE), f)
        write(external.run(seed), saved)
    b = json.loads(saved.read_text(encoding="utf8"))
    d = dict(
        canary=CANARY,
        registration=REGISTRATION,
        freeze=FREEZE,
        seed=seed,
        switch=s,
        controls=c,
        external=b,
        **audit,
    )
    controls.OUTPUT.write_bytes(records)
    validate(d)
    write(d, OUTPUT)
    print("Saved sealed cases and independent evidence.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--reproduce", action="store_true")
    parser.add_argument("--followup", action="store_true")
    args = parser.parse_args()
    if args.followup:
        followup()
    else:
        main(args.reproduce)
