"""Offline operator pairing of a Runoscope process capture with one native Claude Code log."""

import argparse
from bisect import bisect_left
from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys

from inspect_log import case
from source import CANARY
import traces

SCHEMA = "interleave.pair.v1"
FILES = ("trace", "receipt", "log")
NEARBY_SECONDS = 5
MARKER = "INTERLEAVE_LOG_SHA256="
VISIBLE = {
    "process.start",
    "process.exit",
    "process.stdout",
    "process.stderr",
    "terminal.output",
}
LIMITS = [
    "The Runoscope receipt covers the process trace only. The local manifest records an operator pairing and can be replaced.",
    "A matching stdout digest, when present, is a statement by the recorded process. It cannot prove how the log was produced.",
    "Time alignment assumes a shared clock. Nearby events do not establish causality, completeness or actor identity.",
    "Only native Claude Code timing and input length enter the frozen score. A flag invites review.",
]


class Rejected(Exception):
    """Only fixed, content-free diagnostics may reach the terminal."""


def require(ok, reason):
    if not ok:
        raise Rejected(reason)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def contained(root, name):
    # Manifests are local records. Never follow a path outside their directory.
    require(
        isinstance(name, str)
        and name
        and "\\" not in name
        and ":" not in name
        and not PureWindowsPath(name).anchor
        and ".." not in Path(name).parts,
        "Unsafe evidence reference",
    )
    p = (root / name).resolve(strict=True)
    require(
        p.is_relative_to(root)
        and p.is_file()
        and p.relative_to(root).as_posix() == name,
        "Expected a relative evidence file within the manifest directory",
    )
    return p


def verify(binary, paths, hashes, public_key):
    # Only the CLI selects the binary. Trace fields and receipt paths are never executed.
    exe = shutil.which(binary)
    require(exe is not None, "Runoscope executable unavailable")
    exe = Path(exe).resolve(strict=True)
    require(exe.suffix.lower() not in {".cmd", ".bat"}, "Use a native Runoscope binary")

    def check(args):
        result = subprocess.run(
            [str(exe), *map(str, args)],
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=120,
            check=False,
        )
        require(result.returncode == 0, "Runoscope verification failed")
        return result.stdout

    trace, receipt = paths["trace"], paths["receipt"]
    summary = json.loads(check(["verify", trace, "--json"]))
    file_hash = "sha256:" + hashes["trace"]
    require(
        summary["hash_chain_valid"] is True
        and summary["trace_file_sha256"] == file_hash,
        "Verified digest mismatch",
    )
    args = ["receipt", "verify", trace, receipt]
    if public_key:
        args.extend(["--public-key", public_key])
    response = check(args).decode("utf8").splitlines()
    require(
        "receipt: valid" in response and "file sha256: " + file_hash in response,
        "Unexpected receipt verification result",
    )
    if "signature: valid ed25519" in response:
        return "Ed25519, pinned key" if public_key else "Ed25519, embedded key only"
    require(
        not public_key and "signature: unsigned" in response,
        "Signature verification required",
    )
    return "unsigned"


def timestamp(value):
    t = datetime.fromisoformat(value)
    require(t.tzinfo is not None, "Missing timezone")
    return t.astimezone(timezone.utc)


def process_window(path, log_hash):
    previous = None
    start = end = None
    recorded = False
    events = []
    for seq, (_, e) in enumerate(traces.records(path), 1):
        t = timestamp(e["timestamp"])
        k = e["kind"]
        require(
            type(e["seq"]) is int and e["seq"] == seq,
            "Runoscope sequence discontinuity",
        )
        require(previous is None or previous <= t, "Runoscope clock reversed")
        previous = t
        if seq == 1:
            require(
                k == "trace.header"
                and e["data"]["schema_version"] == "runo.trace.v1"
                and e["data"]["mode"] in ("record", "guard"),
                "Expected a Runoscope v1 process capture",
            )
        elif k == "trace.header":
            raise Rejected("Multiple trace headers")
        if k == "process.start":
            require(start is None, "Duplicate process start")
            start = t
        if k == "process.exit":
            require(start is not None and end is None, "Unexpected process exit")
            end = t
        if k == "process.stdout":
            line = e["data"]["line"]
            if MARKER in line:
                require(not recorded, "Multiple stdout log digests")
                require(line == MARKER + log_hash, "Recorded log digest mismatch")
                recorded = True
        if k in VISIBLE:
            require(
                start is not None and (end is None or k == "process.exit"),
                "Process output outside its capture window",
            )
            events.append((t, seq, k))
    require(start is not None and end is not None, "Missing process boundaries")
    return start, end, events, recorded


def aligned_rows(path, start, end):
    for _, e in traces.records(path):
        if e.get("isSidechain") or e["type"] not in traces.RELEVANT:
            continue
        require(
            e.get("timestamp") and start <= timestamp(e["timestamp"]) <= end,
            "Native event untimed or outside the recorded process window",
        )
    rows, _ = traces.parse([path], traces.session_id(path), "local")
    require(rows, "No native tool calls to review")
    return rows


def nearby(value, events):
    clock = timestamp(value)
    i = bisect_left(events, (clock,))
    matches = []
    for t, seq, kind in events[max(0, i - 1) : i + 1]:
        delta = (t - clock).total_seconds()
        if abs(delta) <= NEARBY_SECONDS:
            matches.append(
                dict(seq=seq, kind=kind, timestamp=t.isoformat(), offset_s=delta)
            )
    return matches


def score(rows, events):
    flags = []
    for row in rows:
        c = case(row, "claude_code")
        if c["verdict"] == "review":
            fields = (
                "call_index",
                "timestamp",
                "gap_s",
                "input_chars",
                "residual_s",
                "cutoff_s",
            )
            flags.append(
                {**{k: c[k] for k in fields}, "nearby": nearby(row.timestamp, events)}
            )
    return dict(
        calls=len(rows),
        gaps=sum(r.gap_s is not None for r in rows),
        flagged=len(flags),
        flags=flags,
        nearby_seconds=NEARBY_SECONDS,
        actor_type=None,
        confidence=None,
    )


def save_new(path, record):
    data = json.dumps(record, allow_nan=False, indent=2) + "\n"
    with path.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(data)


def run(args):
    bind = args.action == "bind"
    root = args.manifest.parent.resolve(strict=True)
    if bind:
        inputs = {}
        for key in FILES:
            path = getattr(args, key).resolve(strict=True)
            require(
                path.is_relative_to(root),
                "Place the manifest alongside or above the evidence files",
            )
            inputs[key] = path.relative_to(root).as_posix()
    else:
        manifest = json.loads(args.manifest.read_bytes())
        require(
            manifest["schema"] == SCHEMA and manifest["canary"] == CANARY,
            "Wrong pairing manifest",
        )
        inputs = manifest["files"]
    require(set(inputs) == set(FILES), "Invalid evidence set")
    paths = {k: contained(root, inputs[k]) for k in FILES}
    require(len(set(paths.values())) == len(FILES), "Expected distinct evidence files")
    public = args.public_key.resolve(strict=True) if args.public_key else None

    def fingerprints():
        h = {k: digest(v) for k, v in paths.items()}
        if public:
            h["public_key"] = digest(public)
        return h

    hashes = fingerprints()
    if not bind:
        require(
            hashes == manifest["evidence_sha256"],
            "Evidence or pinned key changed since binding",
        )
    signature = verify(args.runoscope, paths, hashes, public)
    start, end, events, recorded = process_window(paths["trace"], hashes["log"])
    rows = aligned_rows(paths["log"], start, end)
    require(fingerprints() == hashes, "Evidence changed during verification")
    pairing = dict(
        canary=CANARY,
        schema=SCHEMA,
        files=inputs,
        evidence_sha256=hashes,
        signature=signature,
        log_digest_recorded=recorded,
        pairing="operator-selected",
        window_utc=[start.isoformat(), end.isoformat()],
    )
    if bind:
        save_new(args.manifest, pairing)
        print(
            f"Operator paired one native log with a verified process trace ({signature})."
        )
    else:
        require(pairing == manifest, "Pairing manifest mismatch")
        result = score(rows, events)
        report = dict(
            canary=CANARY,
            schema="interleave.review.v1",
            pairing="operator-selected",
            signature=signature,
            log_digest_recorded=recorded,
            evidence_sha256=hashes,
            limitations=LIMITS,
            **result,
        )
        save_new(args.out, report)
        print(f"Runoscope verification passed ({signature}).")
        print(
            f"{result['calls']} native calls | {result['gaps']} scored gaps | {result['flagged']} flagged"
        )
        for f in result["flags"][:3]:
            links = ", ".join(f"{x['kind']} #{x['seq']}" for x in f["nearby"]) or "none"
            print(
                f"Call {f['call_index']} | gap {f['gap_s']:.3f} s | nearby events {links}"
            )
    print("Log digest in recorded stdout: " + ("matched" if recorded else "absent"))
    print(
        "Receipt covers the process trace only. Pairing is local. No actor attribution."
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("bind", "review"):
        op = sub.add_parser(action, allow_abbrev=False)
        op.add_argument("--manifest", required=True, type=Path)
        op.add_argument(
            "--runoscope", default="runoscope", help="Trusted Runoscope executable"
        )
        op.add_argument(
            "--public-key",
            type=Path,
            help="Independently trusted Ed25519 public key, repeat for review",
        )
        for arg in FILES if action == "bind" else ("out",):
            op.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        run(args)
    except Rejected as error:
        print(str(error), file=sys.stderr)
        return 1
    except FileExistsError:
        print("Output exists. Choose a new filename.", file=sys.stderr)
        return 1
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        OverflowError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        print(
            "Pairing rejected. Check local evidence, file access and timestamps.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
