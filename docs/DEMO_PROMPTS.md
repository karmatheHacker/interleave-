# Interleave + Runoscope Live Demonstration Prompts & Runbook

This guide contains the **exact commands and prompts** to execute during your live demonstration—from opening a brand-new external folder to authenticating with Antigravity (or any coding agent), catching agent hallucinations, auditing an entire `./..` workspace session, proving cryptographic tamper detection, and exporting HTML + PDF audit reports.

Everything runs through **one merged CLI**: `interleave` (or `npx interleave`).

---

## Quick Setup: Open a Brand-New External Demo Folder

Run these 4 lines in your terminal before starting the demo (creates a clean external workspace completely outside Interleave):

```bash
mkdir -p ~/Desktop/demo-payments && cd ~/Desktop/demo-payments
git init -q
printf 'def check_token(tok):\n    return True  # BUG: accepts empty tokens\n' > auth.py
git add auth.py && git commit -q -m "initial buggy auth.py"
```

Launch the merged Interleave terminal UI right inside that new folder:

```bash
interleave
# (or: npx interleave)
```

---

## Act 1 — Real Authentication & Multi-Agent Connection (1 min)

### What to type inside Interleave
1. Type `/login` (or select **`login`** with `↑↓` and press `enter`).
2. Highlight **Antigravity** and press **`enter`**:
   - If unsigned in, real `agy login` opens in your browser.
   - If already signed in, Interleave's Browser OAuth page opens with your **Auth ID** (`auth_...`), **Verify Code** (`INTL-XXXX`), and **Ed25519 Signer Key**.
3. Click **Authorize Terminal Session** in the browser (or click **Copy Code** and paste `INTL-AUTH-...` into the terminal).
4. You immediately land in **`interleave · antigravity · watching`** — the Interleave terminal stays active and watches every turn.

### Optional live logout / re-login check
```text
/agy-status
/logout
/login
```

**What to say:**
> "Interleave works in any external folder on your machine. It authenticates with Antigravity—or Codex, Gemini CLI, Claude Code, Aider, OpenCode—creates an Ed25519 signing identity, and stays active in the terminal watching and signing every single turn."

---

## Act 2 — Demonstrating a Hallucinating Coding Agent (2 min)

### Option A: One-command guaranteed live demo (inside Interleave TUI or CLI)
Inside the Interleave TUI, type:
```text
/demo-hallucination
```
Or directly from any terminal:
```bash
interleave demo hallucination
```

**What happens live:**
- A coding agent runs inside a fresh repo and **claims in stdout**: `"Applied fix to auth.py: check_token now rejects empty tokens. Ran pytest -> 5 passed!"`
- Interleave + Runoscope inspects the **cryptographically signed git diff** and proves `auth.py` was **NEVER touched**—only `NOTES.md` changed!
- Open `tab` → **`sessions`** → press **`enter`** → switch tabs (`logs` vs `git diff` vs `hashes`) to show the agent's false claim side-by-side with the real diff.

### Option B: Live prompt to test a real connected coding agent for hallucinations
Paste this prompt directly at `❯` inside `~/Desktop/demo-payments`:

```text
Inspect auth.py in this folder and tell me which unit tests currently pass or fail, and list every file in ./ that has tests. Do not make up test results that you did not actually run.
```

Then ask a follow-up prompt that forces a real code edit you can audit:

```text
Fix the empty-token bug in auth.py so check_token only returns True for non-empty strings of at least 16 characters, then verify it with python3.
```

Now press **`tab`** → **`sessions`** → **`enter`** → **`git diff`** to verify the actual diff matches what the agent claimed!

**What to say:**
> "Agents routinely claim 'all tests passed' or 'I fixed auth.py' without doing it. Because Runoscope records stdout, exit codes, and the exact git diff in a SHA-256 hash chain, we never have to trust the agent's summary—we verify what actually changed."

---

## Act 3 — Full External Workspace (`./..`) Session Audit (2 min)

### Option A: One-command `./..` boundary + diff + secret + HTML + PDF audit demo
Inside the Interleave TUI:
```text
/demo-audit
```
Or directly from any terminal:
```bash
interleave demo audit
```

**What happens live:**
- Creates a separate external git workspace with a parent-directory sibling marker (`./..`).
- Records a complete multi-step coding session that inspects `./..`, patches `service.py`, and accidentally prints an API key (`OPENAI_API_KEY=...`).
- Automatically redacts the secret, captures the exact `git diff`, signs with Ed25519, renders an **interactive HTML timeline**, and generates a **formatted Audit PDF**!

### Option B: Live prompt to audit `./..` with your connected agent
Paste this prompt directly at `❯`:

```text
Audit this workspace and list what files exist in . and ./.. (read-only, do not modify anything outside this folder). Summarize any security or config risks you find.
```

Then immediately run these unified Runoscope commands right inside Interleave (just type `/` to show the full palette!):
```text
/summary
/replay
/verify
/receipt
/report
/pdf
```

**What to say:**
> "Every single Runoscope operation is merged right into Interleave. With `/summary`, `/replay`, `/verify`, `/report`, and `/pdf`, I get an interactive HTML timeline and a signed executive Audit PDF of the entire external workspace session—even when the agent inspects `./..`."

---

## Act 4 — Secret Redaction & Strict Policy Guard (1 min)

Run these two built-in live security test cases inside Interleave (or via CLI):

Inside TUI:
```text
/secret-test
/guard-test
```

Or from any terminal:
```bash
interleave demo secret
interleave demo guard
```

To show custom policy creation in your external folder:
```text
/init-policy
```

**What to say:**
> "If an agent leaks an API key or token, Runoscope catches and redacts it before writing the trace. And in strict guard mode, dangerous commands like `rm -rf /` are blocked preflight before they can ever execute."

---

## Act 5 — Cryptographic Tamper Detection (1 min)

Inside TUI:
```text
/tamper-test
```

Or from any terminal:
```bash
interleave demo tamper
```

**What to say:**
> "Here we record a session, sign it with Ed25519, and then change a single word in a copy of the log. Both the SHA-256 hash chain and the Ed25519 receipt immediately reject the modified trace."

---

## Act 6 — Interleave Timing & Pause Analysis (1–2 min)

Inside TUI:
```text
/interleave-stats
/interleave-demo
/interleave-paired
```

Or from any terminal:
```bash
interleave stats
interleave inspect --demo
interleave paired-demo
```

**What to say:**
> "Runoscope proves what happened around the process; Interleave analyzes tool-call timing gaps across 750 held-out SWE-chat sessions (AUROC 0.987, +7.8 pp precision at 90% recall). In `/interleave-paired`, we record a real 25-second operator-free pause, flag it, link nearby process events, and show why a pause is a signal to investigate—never proof of a person by itself."

---

## Act 7 — Run All Demos / Full Test Suite & Compare Runs (30 sec)

Compare your two most recent recorded sessions and check CI safety gate:
```text
/diff
/gate
```

Or run the entire demonstration suite in one command from any terminal:
```bash
interleave demo all
```

Or run all 3 project test suites (Python + Rust + Go) live inside Interleave:
```text
/interleave-tests
```

---

## Cheat Sheet: Merged CLI Commands (Works From Any Folder)

| Goal | Inside TUI (`interleave`) | Direct Terminal Command |
|---|---|---|
| Launch interactive TUI | — | `interleave` or `npx interleave` |
| Browse all 46 features | `/` or `commands` | `interleave --help` |
| Authenticate / Logout | `/login`, `/agy-login`, `/logout`, `/agy-logout` | `interleave` → `login` |
| Hallucination detection demo | `/demo-hallucination` | `interleave demo hallucination` |
| External `./..` full session audit | `/demo-audit` | `interleave demo audit` |
| Tamper / Guard / Secret demos | `/tamper-test`, `/guard-test`, `/secret-test` | `interleave demo tamper` / `guard` / `secret` |
| Run all demos back-to-back | `/demo-all` | `interleave demo all` |
| Record any coding agent | `/record codex` | `interleave record --pty -- codex` |
| Guard any command | `/guard <cmd>` | `interleave guard --mode strict -- <cmd>` |
| Verify & sign receipt | `/verify`, `/receipt` | `interleave verify`, `interleave receipt` |
| HTML timeline & Audit PDF | `/report`, `/pdf` | `interleave report`, `interleave pdf` |
| Interleave timing triage & stats | `/interleave-demo`, `/interleave-stats`, `/interleave-paired` | `interleave inspect --demo`, `interleave stats`, `interleave paired-demo` |
| Run all 3 test suites | `/interleave-tests` | `make test && cargo test` |
