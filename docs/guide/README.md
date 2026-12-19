# Runoscope External Coding Agent Guide

This folder explains **how to run Runoscope on any external coding agent in any external coding workspace**, **how to tell what happened and verify the evidence**, **how to create PDF reports**, and **how to demonstrate everything end-to-end**.

## Contents

- [README.md](README.md) — Complete process for external workspaces & coding agents (this file)
- [HOW_TO_CREATE_PDF.md](HOW_TO_CREATE_PDF.md) — How to generate PDFs (both the playbook PDF and per-trace audit PDFs)
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — Step-by-step live demonstration script with talking points
- [make_pdf.py](make_pdf.py) — Standalone ReportLab script (`uv run --script`) that generates PDFs
- [run_demo.sh](run_demo.sh) — One-command runnable demo in an isolated external git workspace

---

## 1. One-Time Setup: Make `runoscope` Available Everywhere

To use Runoscope inside **any external coding workspace** on your machine (not just inside this repo), build the binary once and put it on your `PATH`:

```bash
# Option A: Build release binary inside this repo and symlink it into ~/.local/bin
cargo build --release --locked --manifest-path /Users/rabindranath/Desktop/interleave/runoscope/Cargo.toml
mkdir -p ~/.local/bin
ln -sf /Users/rabindranath/Desktop/interleave/runoscope/target/release/runoscope ~/.local/bin/runoscope

# Option B: Install directly into ~/.cargo/bin (usually already on PATH)
cargo install --path /Users/rabindranath/Desktop/interleave/runoscope --locked
```

Verify from **any** directory:

```bash
runoscope --version
runoscope doctor
runoscope agents --versions
```

`runoscope agents` scans your `PATH` and tells you which coding agent CLIs are installed (Codex, Claude Code, OpenCode, Aider, Goose, Gemini CLI, Cline, Cursor).

---

## 2. How to Run Runoscope on Any External Coding Agent in Any External Workspace

Runoscope works with **any** coding agent through two universal integration patterns:

### Pattern A: CLI / Terminal Coding Agents (`record` or `guard`)

Works for **Codex, Claude Code, Gemini CLI, OpenCode, Aider, Goose, or any custom CLI script**.

1. `cd` into the external workspace (or stay anywhere and pass `--repo /path/to/external-workspace`).
2. Wrap the agent command after `--`. Use `--pty` for interactive terminal UIs, and set `--timeout-seconds` for longer sessions (PTY defaults to 300s).

```bash
cd /path/to/your-external-project

# Interactive Codex session
runoscope record --pty --timeout-seconds 3600 -- codex

# Interactive Claude Code session
runoscope record --pty --timeout-seconds 3600 -- claude

# Interactive Gemini CLI / Aider / OpenCode / Goose
runoscope record --pty --timeout-seconds 3600 -- gemini
runoscope record --pty --timeout-seconds 3600 -- aider
runoscope record --pty --timeout-seconds 3600 -- opencode

# Non-interactive / single-shot agent task (pipes mode, no --pty needed)
runoscope record -o .runoscope/runs/fix-bug.runo.jsonl -- codex exec "fix the failing unit test"

# Run from OUTSIDE the external workspace by passing --repo
runoscope record --repo /path/to/external-project -o /tmp/ext-run.runo.jsonl -- \
  aider --yes --message "add input validation"
```

#### Policy Enforcement (`guard` mode)

If you want Runoscope to actively monitor or block dangerous commands and secret leaks:

```bash
# Create a customizable starter policy file in the external repo
runoscope init-policy

# observe = record findings only
# warn    = block high-risk preflight commands (default)
# strict  = block any preflight policy match
runoscope guard --mode strict --policy runoscope.policy.json --pty -- codex
```

### Pattern B: IDE / GUI / MCP-Based Coding Agents (`mcp-proxy`)

For GUI editors or agents you cannot launch as a single CLI command (**Cursor, Windsurf, Cline, VS Code Copilot, Claude Desktop, Antigravity, or any MCP client**), wrap each MCP stdio server with `runoscope mcp-proxy`.

Instead of configuring your IDE to launch:
```json
{
  "command": "npx",
  "args": ["-y", "@modelcontextprotocol/server-filesystem", "/path/to/external-project"]
}
```

Configure it to launch through Runoscope:
```json
{
  "command": "runoscope",
  "args": [
    "mcp-proxy",
    "-o", "/path/to/traces/mcp-filesystem.runo.jsonl",
    "--",
    "npx", "-y", "@modelcontextprotocol/server-filesystem", "/path/to/external-project"
  ]
}
```

Runoscope transparently forwards stdin/stdout JSON-RPC traffic while recording every `tools/call` request, response, timestamp, policy check, and secret scan into a hash-chained `.runo.jsonl` file.

---

## 3. How Can I Tell? (Verification & Inspection Checklist)

After an agent finishes (or stops), Runoscope leaves a hash-chained `.runo.jsonl` file (default: `.runoscope/runs/record-<uuid>.runo.jsonl`). Here is **how you can tell** what happened and whether the record is trustworthy:

| Question | Command | What to look for |
|---|---|---|
| **Did Runoscope actually capture the run?** | `runoscope summary <trace>` (or `--json`) | Shows `run_id`, detected `agent`, `capture_mode`, total `events`, `exit_code`, `risks`, and `changed_files`. |
| **Was the trace modified or truncated?** | `runoscope verify <trace>` | Prints `hash chain: valid`, `receipt: sha256:...`, and `file sha256:...`. Any single edited byte breaks the SHA-256 chain. |
| **Can I prove who recorded it?** | `runoscope receipt keygen`<br>`runoscope receipt create <trace> --private-key <key>`<br>`runoscope receipt verify <trace> <receipt> --public-key <pub>` | Prints `receipt: valid` and `signature: valid ed25519`. Pinning `--public-key` prevents someone from re-signing a forged trace with their own key. |
| **What did the agent print & change in Git?** | `runoscope report <trace>` | Generates a single self-contained `.html` timeline with search, risk-only filtering, git status before/after, and full git diff. |
| **Can I replay the exact terminal output?** | `runoscope replay <trace> --metadata` | Replays stdout/stderr/terminal chunks with sequence numbers and UTC timestamps. |
| **How do two agent runs compare?** | `runoscope diff <left.runo.jsonl> <right.runo.jsonl>` | Compares event counts, risk counts, exit codes, and changed files across runs or across agents. |
| **Should CI/review allow this run?** | `runoscope gate <trace> --max-high 0 --max-critical 0` | Exits `0` on pass, non-zero if exit code failed, timed out, or risk budget was exceeded. |
| **How do I turn the trace into a PDF?** | `uv run --script runoscope-guide/make_pdf.py --trace <trace> --out audit.pdf` | Produces a formatted PDF audit report with metadata, verification hashes, changed files, risks, and event timeline. |

### What Runoscope CAN vs. CANNOT Tell You

- **CAN tell you:**
  - Exact UTC start/end timestamps and duration of the wrapped process (or each MCP JSON-RPC call).
  - What stdout/stderr/PTY output occurred and in what order (with automatic secret redaction unless `--no-redact` is passed).
  - Exact Git working tree status before and after the run, plus the exact `git diff` and changed file list.
  - Whether dangerous command patterns or leaked secrets were detected, and whether the trace has been tampered with since capture.
- **CANNOT tell you by itself:**
  - Private internal prompts/thoughts inside an agent if they were neither printed to the terminal nor sent over an audited MCP server.
  - Who physically typed on the keyboard or why a pause happened — **a pause is not a person** (that requires pairing with native delivery logs or independent records).

---

## 4. Optional: Pairing with Interleave Timing Review

If the external agent produces a compatible native Claude Code session JSONL (with timezone-aware timestamps), you can cryptographically bind the Runoscope capture to the native log and run Interleave's pause reviewer:

```bash
d=.cache/my-session
uv run --frozen python runoscope_review.py bind \
  --runoscope "$(which runoscope)" \
  --public-key "$d/signer.pub" \
  --manifest "$d/pair.json" \
  --trace "$d/trace.runo.jsonl" \
  --receipt "$d/receipt.json" \
  --log "$d/native.jsonl"

uv run --frozen python runoscope_review.py review \
  --runoscope "$(which runoscope)" \
  --public-key "$d/signer.pub" \
  --manifest "$d/pair.json" \
  --out "$d/review.json"
```

This verifies the Ed25519 signature + hash chain, flags tool-call gaps exceeding Interleave's length-adjusted threshold (`residual >= 16.45s`), and attaches all Runoscope events within ±5 seconds of each flag.

---

## 5. Quick Start: Run the Full Demo & Generate PDFs Now

From the repository root:

```bash
bash runoscope-guide/run_demo.sh
```

See [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for the live walkthrough and [HOW_TO_CREATE_PDF.md](HOW_TO_CREATE_PDF.md) for PDF generation details.
