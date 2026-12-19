"""One prospective SWE-chat evaluation. No replay and no original test access."""

from collections import defaultdict
from hashlib import sha256
import json
import subprocess
from pathlib import Path
import numpy as np

from challenge import load, write, SEED
from evidence import evaluate, record, weights, ratio, support, DRAWS
from frozen import A, B, BIN, verify
import metrics
import sampling
import robustness
from source import CANARY

RECEIPT = Path(".cache/replication/started.json")


def take(frame, mask):
    return {k: x[mask] for k, x in frame.items()}


def rate_bin(rate):
    return "none" if not rate else ("loose" if rate < BIN else "close")


def discrimination(frame, seed):
    gap, size = frame["gap"], frame["size"]
    return evaluate(
        frame["sid"],
        frame["y"],
        {"gap": gap, "residual": gap - (A + B * size)},
        seed=seed,
    )


def certify(table):
    """A reported interval requires all registered draws. Keep the valid count."""
    if isinstance(table, list):
        for item in table:
            certify(item)
    if isinstance(table, dict):
        if "ci95" in table:
            for k, ci in table["ci95"].items():
                if ci["valid"] < DRAWS:
                    table["point"][k] = None
                    ci.update(low=None, high=None)
        for value in table.values():
            certify(value)
    return table


def all_checks(frame, seed):
    sid, y, gap, reply = (frame[k] for k in ("sid", "y", "gap", "reply"))
    stats = discrimination(frame, seed)
    # Independent direct ranks check the faster bootstrap implementation during
    # this same evaluation. An implementation disagreement must never be published.
    for name, score in (("gap", gap), ("residual", gap - (A + B * frame["size"]))):
        if stats["status"] == "ok":
            direct = metrics.rank_stats(score, y)
            for field in ("auroc", "precision_90", "precision_80", "precision_60"):
                if not np.isclose(
                    stats["point"][name + "_" + field],
                    direct[field],
                    rtol=0,
                    atol=1e-12,
                ):
                    raise ArithmeticError("Direct and clustered ranks differ")
    out = defaultdict(list)
    if stats["status"] == "ok":
        n = stats["sessions"]
        inv = np.unique(sid, return_inverse=True)[1]
        w = weights(n, seed)
        for lab in (0, 1):
            denom = np.bincount(inv, weights=(y == lab))
            for t in metrics.LIMITS:
                numer = np.bincount(inv, weights=(y == lab) & (gap < t))
                out[f"label{lab}_under_{t}"] = ratio(w @ numer, w @ denom)
        rng = np.random.default_rng(np.random.SeedSequence(seed).spawn(1)[0])
        neg, pos = gap[y == 0], reply[y == 1]
        if not np.all(np.isfinite(pos)) or np.any(pos < 0):
            raise ValueError("Invalid positive reply latency")
        for row in w:
            duration = np.repeat(neg, row[inv[y == 0]])
            latency = np.repeat(pos, row[inv[y == 1]])
            for k, v in metrics.padding(duration, latency, rng).items():
                out["reply_" + k].append(v)
            full = np.repeat(gap[y == 1], row[inv[y == 1]])
            for k, v in metrics.padding(duration, full, rng).items():
                out["full_gap_" + k].append(v)
            out["original_s"].append(float(duration.sum()))
    for k in [f"label{lab}_under_{t}" for lab in (0, 1) for t in metrics.LIMITS] + [
        "reply_q05_s",
        "reply_floor_s",
        "reply_sample_s",
        "reply_floor_ratio",
        "reply_sample_ratio",
        "full_gap_q05_s",
        "full_gap_floor_s",
        "full_gap_sample_s",
        "full_gap_floor_ratio",
        "full_gap_sample_ratio",
        "original_s",
    ]:
        record(stats, k, out.get(k))
    certify(stats)
    stats["hypotheses"] = metrics.decisions(stats["point"])
    return stats


def logo(held, dev, dev_groups, key, value, seed):
    """Remove matching dev groups, never learn a coefficient on held data."""
    out = support(held["sid"], held["y"])
    if out["status"] != "ok":
        return out
    # Provider timing is parameter-free, even where no dev refit is possible.
    valid = np.isfinite(held["prev_assistant_s"])
    out["S2"] = evaluate(
        held["sid"][valid],
        held["y"][valid],
        {"gap": held["prev_assistant_s"][valid]},
        seed=seed,
    )
    if any(key not in g for g in dev_groups):
        out["status"] = "dev metadata unavailable"
        return out
    matches = np.array([g[key] == value for g in dev_groups])
    out["excluded_dev_sessions"] = int(matches.sum())
    if not matches.any():
        out["status"] = "no overlapping dev group"
        return out
    train = take(dev, ~matches[dev["sid"]])
    fit = metrics.fit(
        np.column_stack([train[k] for k in ("gap", "y", "size", "reply")])
    )
    if fit is None:
        out["status"] = "no remaining dev fit"
        return out
    gap, size = held["gap"], held["size"]
    frozen, refit = gap - (A + B * size), gap - (fit.a + fit.b * size)
    from evidence import ranks

    ids, g = np.unique(held["sid"], return_inverse=True)
    w = weights(len(ids), seed)
    reference = ranks(g, held["y"], frozen, w)
    revised = ranks(g, held["y"], refit, w)
    for k in revised:
        record(out, k, revised[k])
        record(out, "drop_" + k, reference[k] - revised[k])
    return out


def worst(groups, key):
    scores = {
        k: group["point"][key]
        for k, group in groups.items()
        if group["point"].get(key) is not None
    }
    return min(scores, key=scores.get, default=None)


def analyze(data, groups, dev, dev_groups, seed):
    from intensity import analyze as intensity

    sids = data["sid"]
    indices = defaultdict(list)
    for i, info in enumerate(groups):
        density = rate_bin(float(100 * data["y"][sids == i].mean()))
        for k, v in {**info, "density": density}.items():
            indices[k, v].append(i)
    stats, group_logo, supervision = {}, {}, {}
    for (key, value), ids in sorted(indices.items()):
        name = key + "/" + value
        sub = take(data, np.isin(sids, ids))
        stats[name] = discrimination(sub, seed)
        if key in ("model", "harness", "scenario", "repo", "contributor", "version"):
            group_logo[name] = logo(sub, dev, dev_groups, key, value, seed)
        if stats[name]["status"] == "ok":
            supervision[name] = intensity(sub, seed)
    certify([stats, group_logo, supervision])
    extrema = {}
    for key in sorted({key for key, _ in indices}):
        levels = {name: v for name, v in stats.items() if name.startswith(key + "/")}
        extrema[key] = {
            k: worst(levels, k)
            for k in (
                "gap_auroc",
                "residual_auroc",
                "gap_precision_90",
                "residual_precision_90",
                "delta_precision_90",
            )
        }
    return dict(
        primary=all_checks(data, seed),
        refined=all_checks({**data, "y": data["y2"], "reply": data["reply2"]}, seed),
        strata=stats,
        worst=worst(stats, "residual_auroc"),
        worst_by_family=extrema,
        intensity=certify(intensity(data, seed)),
        intensity_strata=supervision,
        worst_intensity=worst(supervision, "macro_f1"),
        logo=group_logo,
    )


def begin(receipt, payload, cohort, code_commit=None):
    """Refuse duplicate evaluation, including a partially finished run."""
    if payload["fresh"] is not None or receipt.exists():
        raise SystemExit(
            "Fresh evaluation already started. Use make report to render saved evidence."
        )
    receipt.parent.mkdir(exist_ok=True, parents=True)
    with receipt.open("x", encoding="utf8") as stream:
        json.dump(
            dict(
                canary=CANARY,
                freeze=payload["freeze"],
                cohort=cohort,
                code_commit=code_commit,
            ),
            stream,
            indent=2,
        )
        stream.write("\n")


def main():
    payload = load()
    if payload["fresh"] is not None or RECEIPT.exists():
        raise SystemExit(
            "Already evaluated or started. Use make report for offline rendering."
        )
    code_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True
    ).strip()
    dev, dev_groups = sampling.dev_set()
    verify(dev)
    print("Frozen development fit verified. Starting SWE-chat enrollment.", flush=True)
    data, groups, provenance = sampling.collect()
    if len(groups) != sampling.TARGET:
        raise ValueError("Incomplete enrollment")
    cohort = sha256("".join(provenance["transcript_sha256"]).encode()).hexdigest()
    begin(RECEIPT, payload, cohort, code_commit)
    provenance.update(
        code_commit=code_commit,
        cohort=cohort,
        positives_unknown_lag=int(np.sum((data["y"] == 1) & (data["queue"] < 0))),
        positives_typed_ahead=int(np.sum((data["y"] == 1) & (data["queue"] == 1))),
    )
    print(
        "Enrollment complete. Evaluating frozen scores and session intervals.",
        flush=True,
    )
    payload["fresh"] = analyze(data, groups, dev, dev_groups, SEED)
    payload["fresh"]["provenance"] = provenance
    write(payload)
    print("Core estimates saved. Computing registered perturbations.", flush=True)
    robustness_result = certify(robustness.run(data, dev, A, B, SEED))
    robustness_result["extrema"] = robustness._extrema(robustness_result["cells"])
    payload["robustness"] = robustness_result
    write(payload)
    robustness.plot(payload["robustness"])
    print("Saved fresh estimates, support and intervals. No replay performed.")


if __name__ == "__main__":
    main()
