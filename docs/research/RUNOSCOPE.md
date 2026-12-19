# Review a recorded session

Runoscope records what happened around a process. Interleave measures gaps
between tool calls in the native Claude Code log. The review links each
flag to nearby process events within five seconds. Only native timing and
input length enter the score. A pause alone cannot identify an operator.

## Try the synthetic case

Start in the repository root with Git, [uv](https://docs.astral.sh/uv/)
and stable [Rust](https://rustup.rs/) with edition 2024 support.
The first run may download dependencies. No model, account or dataset is needed.

```sh
make runoscope-demo
```

Without Make, run `uv run --frozen python runoscope_demo.py`. To skip
the Cargo build, append `--runoscope PATH` with a trusted executable.
The old `.cache/runoscope` clone is no longer used.

Allow 25 seconds for the intentional sleep after compilation. Expect
**3 native calls, 2 scored gaps and 1 flag**. The demo generates a temporary
signing key, verifies the signed trace, then checks that adding one newline
to the native log prevents a new pairing. The private key is discarded.

Open the directory printed under `.cache/runoscope-demo/`. Compare the
flag in `review.json` with the event sequence numbers in `trace.runo.jsonl`.
The other files are the native log, receipt, public key and pairing manifest.
The example illustrates a false alarm with a known cause.

## Pair your own evidence

Use one Runoscope v1 `record` or `guard` capture with a single process
start and exit. Use one native Claude Code session from that same window
with timezone-aware timestamps and a shared clock. See the
[recorder guide](runoscope/README.md) for capture and receipt commands.

Place the trace, signed receipt and log in an existing private directory
such as `.cache/session/`. Obtain the signer's public key independently.
The example uses a POSIX shell. On Windows use the corresponding
`runoscope.exe` path. Choose new filenames for both outputs.

```sh
cargo build --locked --manifest-path runoscope/Cargo.toml --target-dir runoscope/target
cli=./runoscope/target/debug/runoscope
d=.cache/session
key=/path/to/trusted.pub
uv run --frozen python runoscope_review.py bind \
  --runoscope "$cli" --public-key "$key" --manifest "$d/pair.json" \
  --trace "$d/trace.runo.jsonl" --receipt "$d/receipt.json" --log "$d/native.jsonl"
uv run --frozen python runoscope_review.py review \
  --runoscope "$cli" --public-key "$key" --manifest "$d/pair.json" --out "$d/review.json"
```

Binding verifies the trace and receipt and stores relative paths and SHA-256
digests in `pair.json`. Review repeats verification and checks the files
and key against that manifest. Keep the evidence under the manifest's
directory. If a check fails, inspect the original files, clock and key.
Keep logs, manifests and reports private. They can expose content or timing.

The receipt covers only the process trace. The operator can replace the
manifest. If stdout contains `INTERLEAVE_LOG_SHA256=` followed by the
native log digest, it must match. An absent marker leaves the association
to the operator. Even a matching marker only records what the process
reported. Omitting `--public-key` from both steps allows unsigned receipts
or an embedded key without independent signer verification.

## Maintain the integration

The [original Runoscope revision](https://github.com/Anandb71/Runoscope/commit/26314ef5d6bdcc19706a1c70634261d3b7c9d1a6)
is a merge parent. Its source, [Apache 2.0 license](runoscope/LICENSE),
site and lockfiles live under `runoscope/`. Run standalone recorder commands
from that directory. The root site and research artifacts belong to Interleave.
The nested workflows and action are for the standalone repository.

Run `make runoscope-test` for Rust tests, Python pairing tests and the full
synthetic demo. Run `make test` for the wider Python suite. For upstream
updates, fetch the public repository, review the intended commit and merge
it on a branch with `git merge -Xsubtree=runoscope <commit>`. Check the
diff and rerun both targets. Keep private research history out of public pushes.
