"""Second SWE-chat cohort. Preserve the first receipt and all of its estimates."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import numpy as np

from challenge import load, write, SEED
from frozen import A, B, BIN, CUTOFF
from intensity import analyze as intensity
from job_results import section
from registration import verify_plan
from replicate import all_checks, certify, discrimination, rate_bin, take, RECEIPT
import sampling
from source import CANARY, MANIFEST

REG = "319b9a631ba708b1e4e4ecac2461a1dc265e472c"
FIRST = "582d276cba148d1581b464cb23d6acaa209c148cead336f9c25d2568b7d24605"
OUTPUT = Path("continuation.json")
START = Path("continuation_receipt.json")
SKIP = 263
TARGET = 500


def digest(items):
    return sha256("".join(items).encode("ascii")).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def previous(queue, provenance, cached):
    """Hash check only on skipped files. Never use parser decisions to set the boundary."""
    p = provenance
    if (
        (p["revision"], p["dataset"], p["checked"], p["eligible"], p["cohort"])
        != (sampling.REVISION, sampling.DATASET, SKIP, sampling.TARGET, FIRST)
        or p["candidate_pool"] != len(queue)
        or p["unvisited"] != len(queue) - SKIP
    ):
        raise ValueError("First receipt or metadata order not as registered")
    if digest(p["transcript_sha256"]) != FIRST:
        raise ValueError("Changed transcript manifest")
    if RECEIPT.exists() and read(RECEIPT)["cohort"] != FIRST:
        raise ValueError("Changed primary start receipt")
    prior, hashes, expected = [], [], set(p["transcript_sha256"])
    for r in queue[:SKIP]:
        path = cached(sampling.primary_path(r))
        h = sha256(path.read_bytes()).hexdigest()
        if h in expected:
            hashes.append(h)
            prior.append((r, path))
    if hashes != p["transcript_sha256"] or len(prior) != sampling.TARGET:
        raise ValueError("First enrollment cannot be reconstructed in order")
    for key, n, cap in (
        ("repo_id", "projects", "project"),
        ("user_id", "contributors", "contributor"),
    ):
        counts = Counter(r[key] for r, _ in prior)
        if (len(counts), max(counts.values())) != (p[n], p["maximum_per_" + cap]):
            raise ValueError("First cohort cap accounting mismatch")
    return prior


def collect(first, progress):
    from huggingface_hub import hf_hub_download
    import polars as pl

    def fetch(name, local=False):
        if not name:
            raise ValueError("Missing pointer in certified prefix")
        return Path(
            hf_hub_download(
                sampling.DATASET,
                name,
                repo_type="dataset",
                revision=sampling.REVISION,
                local_files_only=local,
            )
        )

    meta_path = fetch("sessions.parquet", True)
    cols = ["session_id", "repo_id", "user_id", "agent", "transcript_path"]
    meta = pl.scan_parquet(meta_path).select(cols).collect().to_dicts()
    index = {r["session_id"]: r for r in meta}
    if len(index) != len(meta) or len(meta) != first["provenance"]["metadata"]:
        raise ValueError("Metadata changed")
    forbidden = {Path(k).stem for k in read(MANIFEST)["sha256"]}
    queue = sampling.candidates(meta, forbidden, Counter())
    prior = previous(queue, first["provenance"], lambda name: fetch(name, True))
    skip_ids = {r["session_id"] for r in queue[:SKIP]}

    def transcript(sid):
        if sid in skip_ids:
            raise ValueError("Attempt to re-enrol a skipped transcript")
        pointer = sampling.primary_path(index[sid])
        return fetch(pointer) if pointer else None

    print(
        "Verified first ordered cohort. Continuing after the 263 checked files.",
        flush=True,
    )
    data, groups, audit = sampling.enroll(
        meta,
        forbidden,
        transcript,
        TARGET,
        workers=6,
        skip=SKIP,
        prior=[r for r, _ in prior],
        progress=progress,
    )
    hashes = audit["transcript_sha256"]
    if (
        set(hashes).intersection(first["provenance"]["transcript_sha256"])
        or len(set(hashes)) != TARGET
    ):
        raise ValueError("File-content overlap or duplication")
    audit["cohort"] = digest(hashes)
    audit["metadata_sha256"] = sha256(meta_path.read_bytes()).hexdigest()
    # No standalone recomputation of the primary cohort. Only construct pooled input.
    old = [
        sampling.derive(path, r["session_id"], i, "test-fresh", r)
        for i, (r, path) in enumerate(prior)
    ]
    original = sampling.frame(old)
    if len(original["sid"]) != first["primary"]["gaps"] or any(not s[0] for s in old):
        raise ValueError("Pooled input does not match cohort 1")
    pooled = combine(original, data, len(old))
    return data, groups, audit, pooled, [s[1] for s in old] + groups


def combine(old, new, offset):
    if (
        not np.array_equal(np.unique(old["sid"]), np.arange(offset))
        or new["sid"].min() != 0
    ):
        raise ValueError("Session index mismatch")
    return {
        k: np.concatenate((old[k], new[k] + offset if k == "sid" else new[k]))
        for k in old
    }


def analyze(data, groups):
    sids = data["sid"]
    indices = defaultdict(list)
    for i, info in enumerate(groups):
        density = rate_bin(float(100 * data["y"][sids == i].mean()))
        for k, v in {**info, "density": density}.items():
            indices[k + "/" + v].append(i)
    levels = {}
    for name, ids in sorted(indices.items()):
        levels[name] = discrimination(take(data, np.isin(sids, ids)), SEED)
    return certify(
        dict(
            primary=all_checks(data, SEED),
            refined=all_checks(
                {**data, "y": data["y2"], "reply": data["reply2"]}, SEED
            ),
            intensity=intensity(data, SEED),
            strata=levels,
        )
    )


def begin(payload, path=START):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(payload, stream, allow_nan=False, indent=2)
        stream.write("\n")


def run(first):
    if START.exists():
        raise SystemExit("A second evaluation has already started. Refusing a rerun.")
    progress = dict(eligible=0, checked=0)
    try:
        data, groups, audit, pooled, pooled_groups = collect(first, progress)
    except Exception as exc:
        raise SystemExit(
            f"Stopped before scoring. Cohort 2 eligible {progress['eligible']}/{TARGET}, "
            f"checked {progress['checked']}. {type(exc).__name__}"
        ) from None
    if len(groups) != TARGET or len(pooled_groups) != TARGET + sampling.TARGET:
        raise SystemExit(f"Only {len(groups)} eligible. No evaluation.")
    receipt = dict(
        canary=CANARY,
        registration=REG,
        code_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        prior_cohort=FIRST,
        seed=SEED,
        intercept=A,
        slope=B,
        cutoff=CUTOFF,
        density_cutoff=BIN,
        provenance=audit,
    )
    begin(receipt)
    print("Cohort 2 sealed. Computing frozen metrics.", flush=True)
    result = dict(
        canary=CANARY,
        receipt_sha256=sha256(START.read_bytes()).hexdigest(),
        second=analyze(data, groups),
    )
    write(result, Path(".cache/replication/second.json"))
    print("Computing descriptive pooled metrics.", flush=True)
    result["pooled"] = analyze(pooled, pooled_groups)
    write(result, OUTPUT)


def main():
    verify_plan(REG)
    first = load()["fresh"]
    if not OUTPUT.exists():
        Path(".cache/replication").mkdir(exist_ok=True, parents=True)
        run(first)
    from cohort_report import render

    saved = read(OUTPUT)
    if saved["receipt_sha256"] != sha256(START.read_bytes()).hexdigest():
        raise ValueError("Continuation receipt mismatch")
    second, pooled = saved["second"], saved["pooled"]
    body = render(first, second, pooled)
    section("continuation", body)
    print(body)


if __name__ == "__main__":
    main()
