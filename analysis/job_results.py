"""Append or replace one generated section without touching other results."""

from pathlib import Path
from source import CANARY


def section(key, body, path=Path("RESULTS.md")):
    initial = (
        path.read_text(encoding="utf8") if path.exists() else f"<!-- {CANARY} -->\n"
    )
    start = f"<!-- {key} begin -->"
    end = f"<!-- {key} end -->"
    block = f"{start}\n{body.strip()}\n{end}\n"
    # Keep the byte-counted historical appendix at EOF for its own renderer.
    boundary = "\n## Objective and novelty comparison on dev\n"
    if start in initial or end in initial:
        if initial.count(start) != 1 or initial.count(end) != 1:
            raise ValueError("Invalid result markers")
        left, _, tail = initial.partition(start)
        _, found, right = tail.partition(end)
        if not found:
            raise ValueError("Reversed result markers")
        if boundary in left and not right.strip():
            initial_base = left.rstrip() + "\n"
            before, mark, after = initial_base.partition(boundary)
            value = before.rstrip() + "\n\n" + block + mark + after
        else:
            value = left + block.rstrip() + right
    else:
        before, mark, after = initial.partition(boundary)
        value = before.rstrip() + "\n\n" + block + mark + after
    if value != initial:
        tmp = path.with_suffix(".md.tmp")
        tmp.write_text(value, encoding="utf8", newline="\n")
        tmp.replace(path)
