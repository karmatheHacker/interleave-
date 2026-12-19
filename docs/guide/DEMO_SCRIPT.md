# Live Demonstration Playbook: Runoscope on Any External Coding Agent

Use this playbook to demonstrate **everything** in 5–10 minutes—either automatically via `bash runoscope-guide/run_demo.sh` or step by step live in your terminal.

---

## Before You Start (30 seconds)

Make sure the binary is built and show which coding agents are installed on the machine:

```bash
# Point CLI to your built Runoscope binary (or just `runoscope` if installed on PATH)
CLI=./runoscope/target/debug/runoscope

$CLI doctor
$CLI agents
```

**What to say:**
> "Runoscope is a portable flight recorder for AI coding agents. It doesn't care which LLM or agent CLI you use—it wraps the process or MCP server and records a hash-chained trace of commands, output, git diffs, policy checks, and secret scans."

---

## Demo 1: Record an Agent in an External Coding Workspace (2 minutes)

Create a completely separate external git repo outside Interleave (e.g., `/tmp/external-app`) and wrap a coding task with `runoscope record`:

```bash
DEMO=/tmp/runoscope-external-demo
rm -rf "$DEMO" && mkdir -p "$DEMO/workspace" "$DEMO/evidence"

# Initialize a realistic external coding workspace
git -C "$DEMO/workspace" init -q
git -C "$DEMO/workspace" config user.email "demo@example.com"
git -C "$DEMO/workspace" config user.name "Demo User"
cat <<'EOF' > "$DEMO/workspace/app.py"
def add(a, b):
    return a - b  # intentional bug
EOF
git -C "$DEMO/workspace" add app.py
git -C "$DEMO/workspace" commit -q -m "initial commit"

# Wrap a coding agent action inside that external workspace
$CLI record \
  --repo "$DEMO/workspace" \
  -o "$DEMO/evidence/session.runo.jsonl" \
  -- python3 -c "
from pathlib import Path
p = Path('$DEMO/workspace/app.py')
p.write_text('def add(a, b):\n    return a + b\n')
print('Fixed bug in app.py')
print('Ran quick check: add(2, 3) == 5')
"
```

Now show **"How can I tell what happened?"**:

```bash
# 1. Machine/human summary (agent, events, exit code, risks, changed files)
$CLI summary "$DEMO/evidence/session.runo.jsonl"

# 2. Verify SHA-256 hash chain
$CLI verify "$DEMO/evidence/session.runo.jsonl"

# 3. Render interactive HTML timeline report
$CLI report "$DEMO/evidence/session.runo.jsonl" -o "$DEMO/evidence/session.html"
```

**What to point out:**
- Even though the workspace is completely outside Interleave (`/tmp/runoscope-external-demo/workspace`), Runoscope captured `git.status.before`, stdout, `git.status.after`, and the exact `git.diff` (`return a - b` → `return a + b`).
- Open `session.html` in a browser to show the searchable timeline and diff viewer.

---

## Demo 2: Cryptographic Signing & Tamper Detection (1 minute)

Prove that nobody edited the trace after the run:

```bash
# Generate an Ed25519 keypair
$CLI receipt keygen \
  --private-key "$DEMO/evidence/signer.ed25519" \
  --public-key "$DEMO/evidence/signer.pub"

# Create a signed detached receipt
$CLI receipt create "$DEMO/evidence/session.runo.jsonl" \
  --private-key "$DEMO/evidence/signer.ed25519" \
  -o "$DEMO/evidence/session.receipt.json"

# Verify with the pinned public key -> PASSES
$CLI receipt verify "$DEMO/evidence/session.runo.jsonl" \
  "$DEMO/evidence/session.receipt.json" \
  --public-key "$DEMO/evidence/signer.pub"

# Tamper with ONE word in a copy of the trace -> FAILS IMMEDIATELY
sed 's/Fixed bug/Touched bug/' "$DEMO/evidence/session.runo.jsonl" > "$DEMO/evidence/tampered.runo.jsonl"
$CLI verify "$DEMO/evidence/tampered.runo.jsonl" || echo "Tamper caught by hash chain!"
$CLI receipt verify "$DEMO/evidence/tampered.runo.jsonl" \
  "$DEMO/evidence/session.receipt.json" \
  --public-key "$DEMO/evidence/signer.pub" || echo "Tamper caught by signed receipt!"
```

**What to say:**
> "Every event hashes the previous event's hash, and the Ed25519 receipt signs the final hash and file digest. Changing even one character breaks both `verify` and `receipt verify`."

---

## Demo 3: Guard Mode & Automatic Secret Redaction (1 minute)

Show Runoscope acting as a live safety guardrail:

```bash
# 1. Secret redaction in action (synthetic fake token gets redacted in the trace!)
$CLI record --repo "$DEMO/workspace" -o "$DEMO/evidence/secret-test.runo.jsonl" \
  -- python3 -c "print('OPENAI_API_KEY=sk-proj-1234567890abcdefghijklmnop')"
$CLI summary "$DEMO/evidence/secret-test.runo.jsonl"
$CLI replay "$DEMO/evidence/secret-test.runo.jsonl"

# 2. Guard mode blocking a dangerous command pattern
$CLI guard --mode strict --repo "$DEMO/workspace" -o "$DEMO/evidence/guard-block.runo.jsonl" \
  -- sh -c "rm -rf /tmp/fake" || echo "Guard blocked dangerous command!"
```

**What to say:**
> "By default Runoscope scans output for secrets and redacts them before writing the trace, and `guard --mode strict` blocks dangerous patterns before execution even starts."

---

## Demo 4: Real External Coding Agents & IDE/MCP Proxy (1 minute)

Show how the exact same command wraps any real coding agent in any workspace:

```bash
# Interactive Codex CLI in any project folder:
cd /path/to/any-external-repo
$CLI record --pty --timeout-seconds 3600 -- codex

# Interactive Claude Code / Gemini CLI / Aider / OpenCode:
$CLI record --pty --timeout-seconds 3600 -- claude
$CLI record --pty --timeout-seconds 3600 -- gemini
$CLI record --pty --timeout-seconds 3600 -- aider

# GUI IDE / MCP agent (Cursor, Cline, Windsurf, VS Code):
# Wrap the MCP server command in your IDE's MCP config:
$CLI mcp-proxy -o /tmp/mcp.runo.jsonl -- <your-mcp-server-command>
```

---

## Demo 5: Generate Polished PDF Reports (30 seconds)

Turn the recorded external workspace trace into a shareable executive/audit PDF, and also generate the guide PDF:

```bash
# Audit PDF directly from the recorded trace + signed receipt
uv run --script runoscope-guide/make_pdf.py \
  --trace "$DEMO/evidence/session.runo.jsonl" \
  --receipt "$DEMO/evidence/session.receipt.json" \
  --out runoscope-guide/out/demo-trace-audit.pdf

# Complete Runoscope External Agent Guide PDF
uv run --script runoscope-guide/make_pdf.py --guide \
  --out runoscope-guide/out/runoscope-external-agent-guide.pdf
```

---

## Demo 6: Paired Runoscope + Interleave Pause Review (30 seconds)

When you also have a native session log, run the built-in paired demo to show Interleave's timing scorer + Runoscope's nearby process events:

```bash
make runoscope-demo
```

And you can even turn its output directory into a PDF with `--review`:

```bash
# Replace <tmp_dir> with the directory printed by `make runoscope-demo`
uv run --script runoscope-guide/make_pdf.py \
  --trace .cache/runoscope-demo/<tmp_dir>/trace.runo.jsonl \
  --receipt .cache/runoscope-demo/<tmp_dir>/receipt.json \
  --review .cache/runoscope-demo/<tmp_dir>/review.json \
  --out runoscope-guide/out/interleave-paired-audit.pdf
```

---

## One-Command Automated Demo

To run Demos 1, 2, 3, and 5 automatically right now:

```bash
bash runoscope-guide/run_demo.sh
```
