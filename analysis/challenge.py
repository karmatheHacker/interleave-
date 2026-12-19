"""Rebuild the registered synthetic study without accessing any real logs."""

import json
from pathlib import Path
import os

from source import CANARY
from frozen import A, B, REGISTRATION
from registration import verify_plan

FREEZE = "a8d78436403f2d776d93da215a9494fe533bfa0f"
SEED = int(FREEZE[:8], 16)
OUTPUT = Path("evidence.json")


def exposure():
    """Use only provenance and the frozen dev allowlist, never original test logs."""
    from cohort import PILOT, PARTIAL
    from dev_windows import dev_ids
    from source import MANIFEST

    ids = {Path(n).stem for n in json.loads(MANIFEST.read_text())["sha256"]}
    dev = set(dev_ids())
    if not dev < ids:
        raise ValueError("Manifest and development cohort disagree")
    prefixes = {s[:8] for s in ids - dev}
    return dict(
        dev=len(dev),
        original_test=len(ids - dev),
        pilot_total=len(PILOT),
        piloted_test=sorted(PILOT & prefixes),
        partial_test=PARTIAL if PARTIAL in prefixes else None,
    )


def write(payload, path=OUTPUT):
    if payload.get("canary") != CANARY:
        raise ValueError("Missing data canary")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    tmp.replace(path)


def load():
    verify_plan(REGISTRATION)
    payload = json.loads(OUTPUT.read_text(encoding="utf-8"))
    if (payload.get("canary"), payload.get("freeze"), payload.get("registration")) != (
        CANARY,
        FREEZE,
        REGISTRATION,
    ):
        raise ValueError("Wrong evidence or freeze")
    return payload


def certify(study):
    """Apply one publication rule across JSON, plot, explorer and report."""
    import stress
    from evidence import DRAWS

    cells = study["cells"]
    for c in cells:
        keys = [c["score"] + suffix for suffix in ("_auroc", "_precision_90")]
        if c["status"] != "ok" or all(c["ci95"][k]["valid"] == DRAWS for k in keys):
            continue
        # Retain the number of valid draws. Never impute a one-class AUROC.
        c.update(status="insufficient valid draws", failure="NA")
        for key, ci in c["ci95"].items():
            c["point"][key] = None
            ci.update(low=None, high=None)
    study["worst"] = {
        s: {k: stress._worst(cells, s, k) for k in ("auroc", "precision_90")}
        for s in stress.SENSORS
    }
    stress.plot(cells)
    return study


def main():
    import stress

    verify_plan(REGISTRATION)
    os.environ.setdefault("MPLBACKEND", "Agg")
    os.environ.setdefault("MPLCONFIGDIR", str(Path(".mplconfig").absolute()))
    payload = (
        load()
        if OUTPUT.exists()
        else dict(
            canary=CANARY,
            freeze=FREEZE,
            registration=REGISTRATION,
            fresh=None,
            robustness=None,
        )
    )
    print(f"Starting synthetic study with frozen seed {SEED}", flush=True)
    payload["exposure"] = exposure()
    payload["stress"] = certify(stress.run(SEED, A, B))
    write(payload)
    print("Synthetic challenge completed", payload["stress"]["worst"])


if __name__ == "__main__":
    main()
