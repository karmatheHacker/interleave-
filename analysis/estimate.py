"""API-free budget estimate from the selected prompt contents."""

import json
import tomllib
from pathlib import Path
import tiktoken

from replay_sample import gate
from surprise import forecast_prompt, judge_prompt


def estimate(batch, cfg):
    encoding = tiktoken.get_encoding("o200k_base")

    def count(text):
        # Approximate chat wrapping for one user message.
        return len(encoding.encode_ordinary(text)) + 7

    twin = [count(forecast_prompt(history)) for _, history, _ in batch]
    judge = [count(judge_prompt(actual, [])) for _, _, actual in batch]
    n = len(batch)
    a, b = cfg["rates"][cfg["twin"]], cfg["rates"][cfg["judge"]]
    max_twin = cfg["samples"] * cfg["twin_tokens"] * n
    max_judge = cfg["judge_tokens"] * n
    total = (
        sum(twin) * a["input"]
        + max_twin * a["output"]
        + (sum(judge) + max_twin) * b["input"]
        + max_judge * b["output"]
    ) / 1e6
    return dict(
        rows=n,
        positive=sum(r.label_v2 for r, _, _ in batch),
        negative=sum(1 - r.label_v2 for r, _, _ in batch),
        sessions=len({r.session_id for r, _, _ in batch}),
        twin_tokens=sum(twin),
        max_twin_prompt=max(twin),
        judge_base_tokens=sum(judge),
        max_twin_output=max_twin,
        max_judge_output=max_judge,
        uncached_estimate_usd=total,
        cap_usd=cfg["cap_usd"],
    )


if __name__ == "__main__":
    cfg = tomllib.loads(Path("replay.toml").read_text())
    batch, audit, _ = gate(cfg)
    print(json.dumps(estimate(batch, cfg), indent=2))
    print("Ambiguous anchors:", sum(a["dropped"] for a in audit.values()))
