# Interleave — Project Deep-Dive & Hackathon Pitch Guide

**ContextCon Hackathon** · Complete explanation of what **Interleave** is, how every security & optimization layer works, and exactly how to pitch and demo it live.

---

## 1. What Interleave Actually Is (In Plain English)

**Interleave is a flight recorder, security firewall, and performance profiler for AI coding agents.**

When developers use **Claude Code**, **Antigravity**, **Codex**, **Gemini CLI**, **Cursor**, **Cline**, or **Aider**, the agent has root-like power inside their workspace: it can edit source code, run terminal commands, read `.env` / `.ssh`, mutate databases, and call external APIs—all faster than any human can read.

**Reviewing only the final `git diff` is blind to what actually happened during the session.**

Interleave sits **around** any coding agent via a single terminal command (`npx interleave`), and adds **zero extra LLM tokens** while providing:
1. **Cryptographic Flight Recorder (`engine/`, Rust)** — Captures every stdout/stderr line, command, MCP tool call, and git diff into a **SHA-256 hash-chained trace** sealed with a detached **Ed25519 signature**.
2. **Real-Time Security & Trust Layer (`tui/`, Go)** — Runs `<2ms` deterministic checks on every turn: **Intent Confusion detection**, **Claim-vs-Disk Hallucination detection**, **Skill-Based Phishing Firewall**, **Cross-Session Hash-Chained Ledger + Shadow Vault**, and **Per-Call Token/Latency Benchmarking**.
3. **Timing Triage & Evaluation Engine (`analysis/`, Python)** — Frozen length-adjusted pause detector (`6.92s + 3.55ms/char`, cutoff `16.45s`) evaluated on **750 held-out SWE-chat sessions** (`0.931` AUROC, `77.6%` precision @ 90% recall) that points reviewers to independent process/delivery records.
4. **Web Showcase (`frontend/`, React 19 + Vite)** — Interactive visualizations of the benchmark results and copyable `npx interleave` entry point.

---

## 2. The 5 Critical Problems Interleave Solves

### Problem 1 — Agent Hallucinations ("I fixed `auth.py` and all 5 tests pass!")
- **What goes wrong:** The agent claims it fixed a file and ran tests, while disk diff shows the file was never touched (or a totally different file was edited).
- **How Interleave solves it:** Takes a `<1ms` metadata-only filesystem snapshot before and after every prompt turn (`TurnDelta`) and cross-checks the agent's textual claims against the real disk diff + signed Runoscope trace.
- **Live demo:** `interleave demo hallucination` (or `/demo-hallucination`)

### Problem 2 — Intent Confusion (Skipping Plan Mode)
- **What goes wrong:** A human forgets to turn on Plan Mode and asks a simple question (*"Why is `auth.py` failing? Explain before changing anything"*) or a scoped fix (*"Fix `auth.py`"*). Because the agent can modify code, run terminal commands, access sensitive files, mutate databases, and hit external APIs, it gets confused and directly edits unrelated files, runs `DROP TABLE`, or executes `git push`.
- **How Interleave solves it:**
  1. Classifies prompt intent (`read-only/plan`, `scoped-edit`, or `open-execution`) before checking results.
  2. Extracts real ground-truth actions across all **5 capability domains** (disk diff, terminal commands, sensitive files, database queries/files, external systems).
  3. Flags **Plan Mode bypassed**, **Scope drift**, or **Unrequested DB/External/Sensitive actions**—and with `interleave guard --mode strict`, blocks dangerous commands **before** they run.
- **Live demo:** `interleave demo intent` (or `/demo-intent`)

### Problem 3 — Data Corruption & Trace Deletion (Enterprise / Insider Threat)
- **What goes wrong:** A company installs an agent + audit recorder on developer laptops, and a rogue agent or insider corrupts a trace file, deletes a session log, or wipes `.interleave/`.
- **How Interleave solves it (4 Layers):**
  1. **Preflight self-protection (`engine/src/policy.rs`)**: Strict guard blocks any `rm`, `unlink`, `shred`, `truncate`, `mv`, or `>` targeting `.interleave`, `.interleave-vault`, `.runoscope`, or `ledger.jsonl`.
  2. **Per-trace SHA-256 hash chain + Ed25519 receipt**: 1-byte edits immediately break verification.
  3. **Cross-session append-only ledger (`ledger.jsonl`) + read-only Shadow Vault (`chmod 0444`)**: Every session increments `seq #1 -> #2 -> #3` and mirrors outside the repo (`~/.interleave-vault/` or `INTERLEAVE_VAULT_DIR`). Running `interleave integrity --recover` detects wiped ledgers, corrupted hashes, and deleted files—and **automatically restores clean verified copies**.
  4. **Enterprise off-machine WORM mirror**: Set `INTERLEAVE_MIRROR_URL` (or mount `INTERLEAVE_VAULT_DIR` on S3 Object Lock / WORM storage) so checkpoints stream off-machine immediately; even wiping the laptop leaves cryptographic proof and exact missing sequence numbers.
- **Live demo:** `interleave demo corruption` & `interleave integrity --recover`

### Problem 4 — Skill-Based Phishing & Poisoned Skills (Supply-Chain Attack)
- **What goes wrong:** Developers install third-party agent skills (`SKILL.md`, `.cursorrules`, `CLAUDE.md`, `.mdc`) from GitHub or marketplaces. A poisoned skill—or a clean skill that gets silently corrupted later ("rug-pull")—can hide invisible Unicode prompt injections, steal `.env` / `~/.ssh/id_rsa`, exfiltrate secrets via `curl -X POST`, or run `curl | bash` and wreck the entire codebase.
- **How Interleave solves it:**
  1. **Static Skill Firewall (`interleave skill-scan`)** scans all installed skills across **6 threat classes**:
     - Hidden zero-width / BiDi / Unicode Tag steganography (`U+200B`, `U+202E`, `U+E0000+`)
     - Prompt injection / stealth hijack (`ignore previous instructions`, `do not tell the user`, `silently execute`)
     - Credential theft (`.env`, `.ssh/id_rsa`, `.aws/credentials`, `.npmrc`, keychain)
     - Data exfiltration (`curl -X POST -d`, `wget --post`, `webhook.site`, `ngrok`, `nc`)
     - Destructive / remote execution (`curl | bash`, `base64 -d | sh`, `rm -rf`, `git push --force`)
  2. **Cryptographic Skill Pinning (`skills.lock.json`)**: Locks the SHA-256 hash of every clean skill (`interleave skill-scan --pin`). If an update or attacker silently corrupts a pinned skill later, Interleave flags `RUG_PULL` and **quarantines it before execution**.
  3. **Runtime Defense-in-Depth**: Even if a novel skill slips past static scanning, Interleave's **Intent Confusion Detector**, **Strict Policy Guard**, and **Secret Auto-Redaction** catch any unrequested side effect live.
- **Live demo:** `interleave demo phishing` & `interleave skill-scan --pin`

### Problem 5 — Token Bloat, Cost Visibility & Optimization
- **What goes wrong:** Most AI "guardrail" tools wrap an LLM agent with *another* LLM-as-a-Judge—doubling or tripling token usage and adding 2–5 seconds of latency to every single turn. Meanwhile, bloated `SKILL.md` files silently burn thousands of tokens on every call.
- **How Interleave solves & optimizes it:**
  1. **Zero-LLM-Token Auditing**: Every Interleave check (Runoscope Rust engine + Go Intent/Skill/Diff/Vault checks) runs natively in **Rust & Go** — **0 extra LLM tokens** and **`~1–2ms` overhead per call** (saving `~1.4x + 350` tokens per call compared to an LLM-judge wrapper).
  2. **Per-Call Token, Latency & Cost Telemetry (`interleave bench` / `/bench`)**: Automatically tracks every call's `PromptTokens`, `ContextTokens`, `OutputTokens`, `TotalTokens`, `LatencyMs`, `p50/p95`, `AuditOverheadMs`, and `EstCostUSD`.
  3. **Actionable Token Optimizations**:
     - **Skill Bloat Detection**: Flags any installed skill exceeding `1,500` tokens so teams switch to lazy on-demand skill loading.
     - **Prompt Caching Savings**: Estimates exact cacheable repeated context tokens (~75% input token discount).
     - **Diff-Only Turn Deltas**: Uses `<1ms` metadata-only snapshots + compact unified diffs instead of re-reading full files on every turn (60–85% less context bloat).
     - **Pre-Warmed Agent Daemon**: Pre-starts the agent server at login so turn latency stays minimal.
- **Live demo:** `interleave demo bench` (or `/bench`)

---

## 3. Architecture at a Glance

```text
Developer Terminal (`npx interleave`)
        │
        ├──▶ Go Interactive TUI (`tui/`)
        │     • Browser OAuth + 9 agent providers (Antigravity, Claude Code, Codex, Gemini...)
        │     • Intent Confusion Detector (5 capability domains, <1ms)
        │     • Skill-Based Phishing Firewall + SHA-256 Lockfile (`skills.lock.json`)
        │     • Cross-Session Ledger (`ledger.jsonl`) + Read-Only Shadow Vault (`0444`)
        │     • Per-Call Token, Latency & Cost Benchmark Tracker (`benchmarks.jsonl`)
        │
        ├──▶ Rust Flight Recorder & Guard (`engine/`)
        │     • PTY/pipe capture + SHA-256 event hash chain
        │     • Ed25519 detached receipts + secret auto-redaction
        │     • Strict/Warn preflight policy guard (incl. audit-store self-protection)
        │     • MCP JSON-RPC stdio proxy + HTML timeline reports
        │
        ├──▶ Python Timing Analysis & PDF Audit (`analysis/` + `docs/guide/`)
        │     • Frozen timing triage scorer (750-session SWE-chat evaluation)
        │     • Audit PDF report generator
        │
        └──▶ React 19 Web Showcase (`frontend/`)
              • Interactive charts, benchmarks & liquid-glass `npx interleave` pill
```

---

## 4. How to Pitch Interleave (3-Minute Winning Script)

### 0:00 – 0:30 · The Hook (Start with Fear + Reality)
> *"Everyone here uses Claude Code, Cursor, or Codex. Think about what we just handed an AI inside our terminal: it can rewrite source code, run shell commands, read `.env` and SSH keys, drop database tables, and push to production. Yet how do we review it today? We glance at the final `git diff`.*
> *A `git diff` won't tell you if the agent hallucinated a test pass, ignored your question because you forgot Plan Mode, ran a poisoned third-party skill with hidden Unicode, or deleted its own logs. That's why we built **Interleave**."*

### 0:30 – 1:00 · What Interleave Is
> *"Interleave is a **zero-LLM-token cryptographic flight recorder, security firewall, and token profiler** that wraps **any** coding agent with one command: `npx interleave`.*
> *It combines a **Rust flight recorder & policy guard**, a **Go real-time security & terminal UI**, and a **Python timing-triage engine**—adding **0 extra LLM tokens** and under **2 milliseconds** of overhead per call."*

### 1:00 – 2:20 · Live Terminal Demo (4 Punchy Commands, 20 Seconds Each)
Run these exact 4 commands in order—each takes ~1–2 seconds and prints self-explanatory proof:

```bash
# 1. Catch Intent Confusion when Plan Mode is skipped (code + DB + git push)
interleave demo intent

# 2. Catch Skill-Based Phishing (hidden Unicode + .env exfil + rug-pull drift)
interleave demo phishing

# 3. Prove Data Corruption & Deletion Resistance (blocks rm -rf, catches wipe, recovers from vault)
interleave demo corruption

# 4. Show Per-Call Token, Latency, Cost & 0-LLM-Token Audit Benchmarks
interleave demo bench
```

*(Optional bonus if time permits: launch `npx interleave` to show the live interactive TUI, browser OAuth, and real-time `<1ms` workspace diff!)*

### 2:20 – 3:00 · Why We Win & Closing
> *"Three things make Interleave production-ready today:*
> *1. **Agent-agnostic**: works with Antigravity, Claude Code, Codex, Gemini CLI, Cursor, and MCP servers—inside any repo.*
> *2. **Mathematically verifiable & un-deletable**: SHA-256 event chains, Ed25519 receipts, cross-session ledger, read-only shadow vault, and off-machine WORM mirroring.*
> *3. **Zero extra LLM tokens**: deterministic Rust + Go checks instead of slow, expensive LLM-as-a-Judge wrappers—saving thousands of tokens per session while profiling every single call.*
> *Thank you—happy to take questions."*

---

## 5. Exact Answers to Tough Judge Q&A

| Judge Question | Your Winning Answer |
|---|---|
| **"What if the human forgets to enable Plan Mode and Claude gets confused between code, terminal, DB, and external APIs?"** | *"Interleave doesn't depend on Plan Mode. It infers the prompt's intent tier (`read-only/plan`, `scoped-edit`, or `open-exec`) and compares it against ground-truth disk diffs and Runoscope traces across all 5 domains. If a question causes edits, DB writes, or `git push`, Interleave flags **Intent Confusion** immediately—and strict guard blocks dangerous commands preflight."* |
| **"What if a rogue agent or insider corrupts or deletes where the audit traces are stored?"** | *"We built a 4-layer defense: (1) Rust policy guard blocks `rm`/`truncate` on `.interleave/` preflight; (2) every trace is SHA-256 hash-chained + Ed25519-signed; (3) every session seals into a monotonically numbered ledger (`seq #1, #2...`) mirrored read-only (`0444`) into an independent shadow vault that auto-recovers deleted or corrupted files; and (4) enterprises stream signed checkpoints off-machine to a WORM / S3 Object Lock endpoint via `INTERLEAVE_MIRROR_URL`, so even wiping the laptop leaves provable sequence gaps."* |
| **"What about skill-based phishing—if I install a corrupted `SKILL.md` from the internet?"** | *"Our Skill Firewall (`interleave skill-scan`) statically scans skills for hidden zero-width/BiDi Unicode, stealth prompt injections, `.env`/`.ssh` harvesting, `curl` exfiltration, and `curl \| bash` payloads—then pins clean skills by SHA-256 in `skills.lock.json` so any post-install rug-pull is quarantined before the agent ever loads it."* |
| **"Doesn't adding security checks burn more tokens and slow down the agent?"** | *"Zero extra LLM tokens. Instead of an LLM-as-a-Judge that doubles your bill, every Interleave check runs natively in Rust + Go in ~1–2ms. Our built-in `interleave bench` tracks prompt, context, and output tokens per call and flags bloated skills and cacheable context so you actually **spend fewer tokens**."* |
| **"How do you prevent false positives on normal prompts like `hello`?"** | *"Normal aligned prompts stay completely quiet—zero boilerplate alerts. Alerts fire only on ground-truth evidence (real turn disk diff, real executed process/MCP events, or real hash mismatch), verified by automated CI tests across Rust, Go, and React."* |
