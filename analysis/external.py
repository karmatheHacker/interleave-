"""Scenario B. External PR timing transfer check using only AgentLogs timeline fields."""

from hashlib import sha256
from pathlib import Path

import numpy as np
import polars as pl

from evidence import DRAWS, evaluate
from replicate import certify
from source import CANARY


DATASET = "risenlab/agentlogs"
REVISION = "26d873c4774c19038b3bfe53acf5931bf5d5798f"
SHARDS = tuple(
    f"pull_request_timelines/part_{i:05d}_of_00004.parquet" for i in range(4)
)
TARGET = 1000
PR = ["repo", "number"]
KEY = [*PR, "event_index"]


def _projection(paths, corrected=False):
    """Keep the scan lazy so the eligibility pass never needs actor fields."""
    pr = pl.col("pull_request").struct
    actor = pl.col("actor").struct
    login = actor.field("login")
    kind = actor.field("type")
    user = (kind.str.to_lowercase() == "user") if corrected else (kind == "User")
    qualifying = (
        pl.col("event").is_in(["commented", "reviewed"])
        & user
        & (login.str.strip_chars() != "")
        & ~login.str.ends_with("[bot]")
    )
    return (
        pl.scan_parquet(
            [str(p) for p in paths], low_memory=True, row_index_name="position"
        )
        .select(
            pr.field("repository").struct.field("full_name").alias("repo"),
            pr.field("number").cast(pl.Int64).alias("number"),
            "event_index",
            "position",
            pl.col("created_at").dt.timestamp("us").alias("time"),
            (pl.col("event") == "committed").fill_null(False).alias("anchor"),
            qualifying.fill_null(False).alias("interaction"),
        )
        .with_columns(
            valid=pl.all_horizontal(
                pl.col("repo").str.strip_chars() != "",
                *(pl.col(k).is_not_null() for k in ("number", "event_index", "time")),
            ).fill_null(False)
        )
    )


def _select(events, seed, exclude_seed=None):
    """Rank using commit availability only. Pool all shards before deduplication."""
    # Collapse invalid records to one bucket for diagnostics. For every valid
    # index keep the earliest physical row in shard order, including noncommits.
    counts = (
        events.select(
            *(pl.when("valid").then(pl.col(k)).alias(k) for k in KEY), "anchor"
        )
        .group_by(KEY)
        .agg(pl.len().alias("rows"), pl.col("anchor").first())
        .group_by(PR)
        .agg(pl.col("rows").sum(), pl.len().alias("unique"), pl.col("anchor").sum())
        .collect(engine="streaming")
    )
    valid = counts.filter(pl.col("repo").is_not_null())
    candidates = valid.filter(pl.col("anchor") >= 2)
    audit = dict(
        events=counts["rows"].sum(),
        invalid_events=counts["rows"].sum() - valid["rows"].sum(),
        duplicate_events=valid["rows"].sum() - valid["unique"].sum(),
        eligible_prs=candidates.height,
    )

    def rank_by_repo(which, excluded):
        best = {}
        for repo, number in candidates.select(PR).iter_rows():
            if repo in excluded:
                continue
            rank = sha256(f"{which}|{repo}|{number}".encode()).digest()
            choice = (rank, repo, number)
            if repo not in best or choice < best[repo]:
                best[repo] = choice
        return best

    excluded = set()
    if exclude_seed is not None:
        prior = rank_by_repo(exclude_seed, set())
        excluded = {repo for _, repo, _ in sorted(prior.values())[:TARGET]}
        audit["excluded_repositories"] = len(excluded)
        audit["eligible_prs"] = sum(
            1 for repo in candidates["repo"] if repo not in excluded
        )
    best = rank_by_repo(seed, excluded)
    audit["eligible_repositories"] = len(best)
    picked = sorted(best.values())[:TARGET]
    if any(repo in excluded for _, repo, _ in picked):
        raise ValueError("Previously evaluated repository in follow-up")
    selected = pl.DataFrame(
        [(repo, number) for _, repo, number in picked],
        schema={"repo": pl.String, "number": pl.Int64},
        orient="row",
    ).with_row_index("sid")
    return selected, audit


def _intervals(rows):
    """Consecutive commits anchor the clock. Tied endpoints never count as inside."""
    sid = rows["sid"].to_numpy()
    times = rows["time"].to_numpy()
    anchors = rows["anchor"].to_numpy()
    interactions = rows["interaction"].to_numpy()
    groups, gaps, labels = [], [], []
    for ix in np.split(np.arange(len(sid)), np.flatnonzero(np.diff(sid)) + 1):
        if not len(ix):
            continue
        calls = times[ix[anchors[ix]]]
        comments = times[ix[interactions[ix]]]
        if len(calls) < 2:
            raise ValueError("Selected PR lost a commit boundary")
        left = np.searchsorted(comments, calls[:-1], side="right")
        right = np.searchsorted(comments, calls[1:], side="left")
        labels.append(right > left)
        gaps.append(np.diff(calls) / 1_000_000)
        groups.append(np.full(len(calls) - 1, sid[ix[0]]))
    if not groups:
        return np.array([], int), np.array([], bool), np.array([], float)
    return np.concatenate(groups), np.concatenate(labels), np.concatenate(gaps)


def _analyze(paths, seed, exclude_seed=None):
    events = _projection(paths, corrected=exclude_seed is not None)
    selected, counts = _select(events, seed, exclude_seed)
    # The join can reorder rows. Restore physical order for duplicate resolution
    # before the final chronological sort. No event text is projected.
    rows = (
        events.filter("valid")
        .join(selected.lazy(), on=PR, how="inner")
        .select("sid", "position", "event_index", "time", "anchor", "interaction")
        .sort("position")
        .unique(["sid", "event_index"], keep="first")
        .sort("sid", "time", "event_index")
        .collect(engine="streaming")
    )
    sid, y, gap = _intervals(rows)
    if len(np.unique(sid)) != selected.height:
        raise ValueError("Selected PR count disagrees with represented PRs")
    counts.update(
        selected_prs=selected.height,
        selected_events=rows.height,
        committed=rows["anchor"].sum(),
        qualifying_interactions=rows["interaction"].sum(),
        zero_duration_gaps=int((gap == 0).sum()),
    )
    measurement = certify(evaluate(sid, y, {"gap": gap}, seed=seed))
    return dict(
        canary=CANARY,
        scenario="B",
        sensor="S4",
        seed=seed,
        bootstrap_draws=DRAWS,
        dataset=DATASET,
        revision=REVISION,
        shards=list(SHARDS),
        target=TARGET,
        counts=counts,
        measurement=measurement,
    )


def run(seed, exclude_seed=None):
    """Use the integer from the first eight hexadecimal digits of the frozen commit."""
    from huggingface_hub import hf_hub_download

    paths = [
        Path(
            hf_hub_download(
                DATASET, shard, repo_type="dataset", revision=REVISION, token=False
            )
        )
        for shard in SHARDS
    ]
    return _analyze(paths, seed, exclude_seed)


def markdown(report):
    """Summarize saved aggregate evidence without accessing source timelines."""
    c, m = report["counts"], report["measurement"]

    def value(k):
        estimate = m["point"][k]
        if estimate is None:
            return "NA"
        ci = m["ci95"][k]
        return f"{estimate:.3f} [{ci['low']:.3f}, {ci['high']:.3f}]"

    link = (
        f"https://huggingface.co/datasets/{report['dataset']}/tree/{report['revision']}"
    )
    lines = [
        "### Scenario B · External pull request timelines (S4)",
        "",
        f"We used the {len(report['shards'])} pull request timeline shards from "
        f"[Risen Lab’s AgentLogs]({link}). Of {c['events']:,} events, "
        f"{c['invalid_events']:,} lacked usable keys or times. We removed "
        f"{c['duplicate_events']:,} duplicate event indices within PRs, retaining "
        "the first valid occurrence in shard order.",
        "",
        f"Among {c['eligible_prs']:,} PRs with at least two commits across "
        f"{c['eligible_repositories']:,} repositories, SHA-256 rank with seed "
        f"{report['seed']} selected {c['selected_prs']:,} PRs, one per repository. "
        "Selection used no discussion labels. We ranked consecutive commit gaps by "
        "elapsed seconds, retaining equal timestamps.",
        "",
        "A positive gap contains a comment or review strictly between the commit "
        "timestamps from a User account with a nonempty login that does not end in "
        "`[bot]`. Events on either boundary do not count. "
        f"The selected timelines include {c['committed']:,} commits and "
        f"{c['zero_duration_gaps']:,} zero-duration gaps.",
        "",
        "| PRs / positive gaps / gaps | AUROC | P90 | P80 | P60 |",
        "|---|---:|---:|---:|---:|",
        f"| {m['sessions']:,} / {m['positives']:,} / {m['gaps']:,} | "
        + " | ".join(
            value("gap_" + k)
            for k in ("auroc", "precision_90", "precision_80", "precision_60")
        )
        + " |",
        "",
        f"Brackets give 95% intervals from {report['bootstrap_draws']:,} whole-PR "
        "bootstrap draws. NA indicates inadequate support or an incomplete interval. "
        "P90, P80 and P60 give precision at the stated recall targets.",
        "",
        "This checks whether longer gaps on agent-associated PRs contain public discussion. "
        "Longer intervals also give comments more time to arrive. Commit timestamps can "
        "reflect author dates rather than pushes. Account filters can miss bots, and a "
        "human comment need not reach or direct an agent. This target differs from "
        "delivery before a tool call and cannot establish who controlled a commit.",
    ]
    if "excluded_repositories" in c:
        lines[0] = "### Scenario B · Disjoint S4 follow-up"
        lines[2:2] = [
            f"We excluded all {c['excluded_repositories']:,} repositories in the first sample before ranking. "
            "The follow-up accepts case-insensitive user account types. "
            "Eligibility totals below exclude those repositories.",
            "",
        ]
    elif c["qualifying_interactions"] == 0:
        lines.extend(
            [
                "",
                "**Measurement failure.** The literal `User` filter found no qualifying interactions. "
                "The [AgentLogs sample](https://github.com/risenlab/agentlogs/tree/main/data/dataset-sample/pull_request_timelines) "
                "uses lowercase `user`. The missing estimate cannot be interpreted as a lack of discussion.",
            ]
        )
    return "\n".join(lines)
