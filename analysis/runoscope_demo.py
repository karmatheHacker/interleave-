"""Record a synthetic operator-free pause, sign the process capture and review it locally."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import time

from runoscope_review import MARKER, digest
from source import CANARY

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache"


def run(*command, **options):
    return subprocess.run(
        list(map(str, command)), check=True, stdin=subprocess.DEVNULL, **options
    )


def binary(override):
    if override:
        return override.resolve(strict=True)
    src = HERE.parent / "engine"
    target = src / "target"
    exe = target / "debug" / ("runoscope.exe" if os.name == "nt" else "runoscope")
    # Let Cargo check freshness even when the executable already exists.
    run("cargo", "build", "--locked", "--target-dir", target, cwd=src)
    return exe.resolve(strict=True)


def synthetic_log(path):
    """Only this child runs inside the recorder. No prompts, model or human intervention."""
    print(CANARY, flush=True)
    with path.open("x", encoding="utf8", newline="\n") as log:

        def emit(event):
            print(json.dumps(event), file=log, flush=True)

        def event(role, block):
            emit(
                dict(
                    type=role,
                    sessionId="synthetic",
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    message=dict(content=[block]),
                )
            )

        emit(dict(type="metadata", canary=CANARY, synthetic=True))
        for i, delay in enumerate((0, 0.25, 25)):
            time.sleep(delay)
            print(f"Synthetic call {i + 1}", flush=True)
            event(
                "assistant",
                dict(
                    type="tool_use",
                    id=str(i),
                    name="Read",
                    input=dict(file_path="example.txt"),
                ),
            )
            event(
                "user",
                dict(
                    type="tool_result", tool_use_id=str(i), content="Synthetic result"
                ),
            )
    print(MARKER + digest(path), flush=True)


def demo(exe):
    base = CACHE / "runoscope-demo"
    base.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(dir=base))
    trace, log, receipt, public, pair, out = (
        root / name
        for name in (
            "trace.runo.jsonl",
            "native.jsonl",
            "receipt.json",
            "signer.pub",
            "pair.json",
            "review.json",
        )
    )
    print(
        "Recording synthetic tool events with an intentional 25-second sleep.",
        flush=True,
    )
    with TemporaryDirectory() as work:
        run("git", "init", "--quiet", cwd=work)
        run(
            exe,
            "record",
            "--repo",
            work,
            "--output",
            trace,
            "--",
            sys.executable,
            Path(__file__).resolve(),
            "--synthetic-child",
            log,
            cwd=work,
            stdout=subprocess.DEVNULL,
        )
    # Create the throwaway signing key after recording. Only its public half persists.
    with TemporaryDirectory() as secrets:
        private = Path(secrets) / "demo.key"
        run(
            exe,
            "receipt",
            "keygen",
            "--private-key",
            private,
            "--public-key",
            public,
            stdout=subprocess.DEVNULL,
        )
        run(
            exe,
            "receipt",
            "create",
            trace,
            "--output",
            receipt,
            "--private-key",
            private,
            stdout=subprocess.DEVNULL,
        )
    cli = [sys.executable, HERE / "runoscope_review.py"]
    trusted = ["--runoscope", exe, "--public-key", public]
    bind = [*cli, "bind", *trusted, "--trace", trace, "--receipt", receipt]
    run(*bind, "--manifest", pair, "--log", log)
    run(*cli, "review", *trusted, "--manifest", pair, "--out", out)
    result = json.loads(out.read_bytes())
    if not (
        result["signature"] == "Ed25519, pinned key"
        and result["log_digest_recorded"] is True
        and (result["calls"], result["gaps"], result["flagged"]) == (3, 2, 1)
        and result["flags"][0]["gap_s"] >= 25
        and result["flags"][0]["nearby"]
    ):
        raise RuntimeError("Unexpected synthetic review. Inspect the local evidence.")
    # A syntactically identical log with one extra newline must fail even on fresh binding.
    with TemporaryDirectory(dir=root) as folder:
        altered = Path(folder) / "changed.jsonl"
        altered.write_bytes(log.read_bytes() + b"\n")
        try:
            run(
                *bind,
                "--manifest",
                root / "tamper-pair.json",
                "--log",
                altered,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as error:
            if (
                error.returncode != 1
                or "Recorded log digest mismatch" not in error.stderr
            ):
                raise
        else:
            raise RuntimeError("A modified native log was accepted")
    print("Tamper check passed. Modified native log rejected before pairing.")
    print("Synthetic evidence:", root.relative_to(HERE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runoscope",
        type=Path,
        help="Trusted local binary in place of the bundled build",
    )
    parser.add_argument("--synthetic-child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.synthetic_child:
        synthetic_log(args.synthetic_child)
    else:
        demo(binary(args.runoscope))


if __name__ == "__main__":
    main()
