"""Dev-only replay comparison on frozen V1 targets, with no test entry point."""

from concurrent.futures import as_completed, ThreadPoolExecutor
from collections import Counter
from decimal import Decimal
from registration import verify_plan
import json
from pathlib import Path
import sys
import time
import tomllib

import tiktoken
from dev_windows import build_batch, dev_ids
from provider import Provider, RequestRejected
from variant_models import (
    forecast,
    judge,
    novelty,
    prepare,
    v2,
    v3,
    N,
    OBJECTIVES,
    VERDICTS,
    NOVELTY,
)


def plan(batch, cfg):
    enc = tiktoken.get_encoding("o200k_base")

    def tokens(t, shape):
        return (
            len(enc.encode_ordinary(t))
            + len(enc.encode_ordinary(json.dumps(shape)))
            + 7
        )

    opts = cfg["comparison"]
    prompts = sum(tokens(forecast(r["history"]), OBJECTIVES) for r in batch)
    ratings = sum(tokens(novelty(r["history"], r["window"]), NOVELTY) for r in batch)
    judge_base = sum(tokens(judge([[], [], []], r["window"]), VERDICTS) for r in batch)
    outputs = N * len(batch) * opts["objective_tokens"]

    def price(name, inputs, generated):
        rate = cfg["rates"][name]
        return (rate["input"] * inputs + rate["output"] * generated) / 1e6

    judging = price(
        cfg["judge"], judge_base + outputs, len(batch) * opts["verdict_tokens"]
    )
    strong = opts["strong_twin"]
    estimate = price(strong, prompts, outputs) + judging
    return dict(
        model=cfg["twin"],
        strong=strong,
        rows=len(batch),
        window_counts=dict(Counter(len(r["window"]) for r in batch)),
        forecast_input_tokens=prompts,
        novelty_input_tokens=ratings,
        v2_estimate_usd=price(cfg["twin"], prompts, outputs) + judging,
        v3_estimate_usd=price(
            cfg["twin"], ratings, N * len(batch) * opts["novelty_tokens"]
        ),
        strong_input_usd=price(strong, prompts, 0),
        strong_estimate_usd=estimate,
        run_strong=estimate < min(5, opts["strong_limit_usd"]),
    )


def process(row, api, cfg, variants):
    for variant in variants:
        for attempt in range(8):
            try:
                if variant == "v3":
                    val, samples = v3(api, cfg, row["history"], row["window"])
                else:
                    model = (
                        cfg["twin"]
                        if variant == "v2"
                        else cfg["comparison"]["strong_twin"]
                    )
                    val, samples = v2(api, cfg, row["history"], row["window"], model)
                row[variant] = val
                row[variant + "_samples"] = samples
                break
            except RequestRejected as e:
                if e.status != 429 or attempt == 7:
                    raise
                time.sleep(min(60, 5 * 2**attempt))


def run(batch, cfg, api, variants):
    def status(n):
        print(
            f"Dev comparison {n}/{len(batch)} | total USD {api.spent_usd:.6f}",
            flush=True,
        )

    process(batch[0], api, cfg, variants)
    status(1)
    with ThreadPoolExecutor(max_workers=cfg["comparison"]["workers"]) as pool:
        jobs = [pool.submit(process, row, api, cfg, variants) for row in batch[1:]]
        try:
            for n, job in enumerate(as_completed(jobs), 2):
                job.result()
                if n % 10 == 0 or n == len(batch):
                    status(n)
        finally:
            for job in jobs:
                job.cancel()


def accounting(folder):
    entries = [
        json.loads(line)
        for line in (folder / "ledger.jsonl").read_text(encoding="utf8").splitlines()
    ]
    grouped = {}
    tasks = {}
    for e in entries:
        if e["state"] == "pending":
            tasks[e["id"]] = e.get("task", "baseline")
        if e["state"] == "billed":
            t = tasks[e["id"]]
            record = grouped.setdefault(
                t,
                dict(
                    requests=0,
                    cost_usd=Decimal(0),
                    input_tokens=0,
                    output_tokens=0,
                    cached_tokens=0,
                ),
            )
            record["requests"] += 1
            record["cost_usd"] += Decimal(e["usd"])
            for key, value in zip(
                ("input_tokens", "output_tokens", "cached_tokens"),
                e["tokens"],
                strict=True,
            ):
                record[key] += value
    for record in grouped.values():
        record["cost_usd"] = float(record["cost_usd"])
    return grouped


def main():
    verify_plan("10132b7")
    cfg = tomllib.loads(Path("replay.toml").read_text(encoding="utf8"))
    if (
        cfg["comparison"]["samples"] != N
        or cfg["temperature"] != 1
        or cfg["seed"] != 20261214
    ):
        raise ValueError("Unexpected replay settings")
    batch = [prepare(r) for r in build_batch()]
    budget = plan(batch, cfg)
    print("Dev only", budget, flush=True)
    if "--estimate" in sys.argv:
        return
    variants = ["v2", "v3"]
    if budget["run_strong"]:
        variants.append("v2_strong")
    api = Provider(cfg)
    try:
        run(batch, cfg, api, variants)
    finally:
        print(
            "Ledger USD",
            api.spent_usd,
            "including outstanding",
            api.reserved_usd,
            flush=True,
        )
    from variant_report import report

    report(
        batch,
        dev_ids(),
        variants,
        budget,
        accounting(api.directory),
        api.directory,
        cfg,
    )


if __name__ == "__main__":
    main()
