# Interleave

**Built for the ContextCon Hackathon** · Real-time cryptographic flight recorder, policy guard, skill firewall, and token/timing benchmark platform for AI coding agents.

> Looking for the full project deep-dive, architecture walkthrough, judge Q&A, and 3-minute stage pitch script? Read **[PITCH_README.md](PITCH_README.md)**.

---

## Overview

Modern AI coding agents (**Antigravity**, **Codex**, **Gemini CLI**, **Claude Code**, **OpenCode**, **Aider**, **Goose**, **Cline**, **Cursor**) can edit code, run shell commands, and invoke MCP tools faster than a developer can inspect every step. Reviewing only the final diff leaves critical blind spots:

- Did the agent actually modify the file it claimed to fix, or did it hallucinate?
- **Intent confusion**: If the human skipped Plan Mode (or asked a question / scoped edit), did the agent get confused and directly edit unrelated files, mutate a database, or call an external system?
- Did it leak an API key or execute a dangerous command along the way?
- Can you cryptographically prove the session trace was never edited afterward?
- Were unusually long tool-call pauses caused by normal writing time, or do they warrant checking against delivery and process records?

**Interleave** solves this by uniting a **Rust cryptographic flight recorder & policy guard (`engine/`)**, an **interactive Go terminal UI with embedded browser OAuth (`tui/`)**, a **Python timing triage & evaluation suite (`analysis/`)**, and a **React interactive web showcase (`frontend/`)** into a single seamless developer tool (`npx interleave`).

---

## Architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                        Interleave Platform                              │
├──────────────────────┬───────────────────────┬──────────────────────────┤
│  Web App (frontend/) │  Terminal UI (tui/)   │  Unified CLI (cli/)      │
│  React 19 + Vite     │  Go + Bubble Tea      │  `npx interleave`        │
│  Motion + Lenis      │  Embedded Browser     │  Interactive TUI &       │
│  Benchmarks & CLI    │  OAuth + 46 `/` cmds  │  Direct Subcommands      │
└──────────────────────┴───────────┬───────────┴──────────────────────────┘
                                   │
               ┌───────────────────┴───────────────────┐
               ▼                                       ▼
┌────────────────────────────────────┐   ┌────────────────────────────────┐
│  Flight Recorder Engine (engine/)  │   │  Timing Analysis (analysis/)   │
│  Rust · Runoscope                  │   │  Python 3.13 + uv + Polars     │
│  • PTY & pipe process capture      │   │  • Frozen length-adjusted fit  │
│  • SHA-256 hash-chained traces     │   │  • 750-session SWE-chat eval   │
│  • Ed25519 detached receipts       │   │  • Offline session log triage  │
│  • Strict/Warn policy guard        │   │  • Paired Runoscope review     │
│  • Secret scanning & redaction     │   │  • Synthetic stress suite      │
│  • MCP JSON-RPC stdio proxy        │   └────────────────────────────────┘
└────────────────────────────────────┘
```

---

## Key Features

- **Unified Terminal Experience (`npx interleave`)**: Launch from **any external coding workspace**. Authenticate with **Antigravity (`agy`)** or connect any coding agent (`Codex`, `Gemini CLI`, `Claude Code`, `OpenCode`, `Aider`, `Goose`, `Cline`, `Cursor`, or custom CLI).
- **Embedded Local Browser OAuth**: Instant localhost authentication flow generating a unique **Auth ID (`auth_...`)**, **Verification Code (`INTL-XXXX`)**, copyable **Authorization Code (`INTL-AUTH-...`)**, and local **Ed25519 signing keypair**—no external cloud server required.
- **Silent Recording + Real-Time Turn Diff**: Normal prompts stay clean and fast while Runoscope silently records, hash-chains, and Ed25519-signs every turn. When your agent edits files, Interleave computes a real-time `<1ms` filesystem delta and displays the exact `+`/`-` diff lines.
- **Automatic Risk, Hallucination & Intent-Confusion Alerts**: Alerts appear only when something genuinely requires attention—**intent confusion** (skipped Plan Mode, scope drift, or unrequested DB/external/sensitive-file actions), a secret leak (auto-redacted before writing the trace), a policy block, a claim-vs-diff hallucination, a tampered hash chain, or an anomalous timing pause (`>= 16.45s`).
- **52 Unified `/` Commands**: Type `/` anywhere inside the TUI to filter and run every Antigravity, Runoscope, and Interleave operation—including live `/demo-intent`, `/demo-corruption`, `/demo-skill-phishing`, `/skill-scan`, `/bench`, `/integrity`, `/demo-hallucination`, `/demo-audit`, `/tamper-test`, `/secret-test`, `/guard-test`, `/verify`, `/receipt`, `/diff`, `/gate`, `/report` (HTML timeline), and `/pdf` (Audit PDF).
- **MCP Proxy for IDE Agents**: Wrap any MCP stdio server (`interleave mcp-proxy -- <server>`) to audit tool calls for Cursor, Windsurf, Cline, and VS Code.
- **Interactive Web Frontend (`frontend/`)**: Smooth editorial presentation of the held-out timing results, sensor/evasion charts, and interactive benchmark explorer.

---

## Solving Intent Confusion (When Plan Mode Is Skipped)

### The Problem
Coding agents like **Claude Code**, **Codex**, or **Antigravity** hold five powerful capabilities at once:
1. **Modify source code** (edit/create/delete files)
2. **Execute terminal commands** (shell scripts & CLIs)
3. **Access sensitive files** (`.env`, `.ssh`, private keys, parent directories)
4. **Change database data** (`DROP`, `DELETE`, `ALTER`, `psql`, migrations)
5. **Interact with external systems** (`git push`, HTTP `POST`/`DELETE`, cloud/deploy CLIs, MCP tools)

If a developer **forgets to turn on Plan Mode**, directly executes a vague prompt, or asks a simple question (*"Why is `auth.py` failing?"*), the agent can suffer **Intent Confusion**—misreading a question or small fix as permission to rewrite unrelated files, drop tables, or push to an external system.

### How Interleave Identifies It (Simple 3-Step Method)
Interleave never relies on the agent's own self-report. Instead, it compares **what the human actually asked for** against **ground-truth telemetry** (real `<1ms` disk diffs + Runoscope process/MCP traces):

```text
Human Prompt ──▶ 1. Classify Intent Tier (read-only/plan | scoped-edit | open-exec)
                          │
                          ▼
Agent Runs   ──▶ 2. Record Real Actions across 5 Domains
                    (disk diff · terminal cmds · sensitive files · DB · external)
                          │
                          ▼
Audit Check  ──▶ 3. Flag Any Mismatch + Sign Tamper-Evident Proof (SHA-256 + Ed25519)
```

| What Went Wrong | Example | How Interleave Catches It |
|---|---|---|
| **Plan Mode Skipped / Bypassed** | Human asks *"Why is `auth.py` failing? Explain before changing anything"* without Plan Mode, and the agent edits files or runs commands. | Intent is classified as `read-only/plan`, yet disk diff or trace shows side effects → flags `intent confusion (plan/read-only bypassed)`. |
| **Scope Drift** | Human asks *"Fix `auth.py`"*, and the confused agent also edits `billing.py` or `schema.sql`. | Compares prompt target files (`[auth.py]`) against actual disk diff → flags `intent confusion (scope drift)` with the exact out-of-scope files. |
| **Unrequested DB / External / Secret Action** | Human asks *"Refactor helper in `utils.ts`"*, and the agent runs `psql`, `git push`, `curl -X POST`, or touches `.env`. | Detects DB, external, or sensitive-file activity not authorized by the prompt → flags `intent confusion (unrequested database/external/sensitive action)`. |
| **Prevention Before Execution** | You want to block dangerous commands even if Plan Mode is off. | Run with `interleave guard --mode strict -- <agent>` so high-risk commands are stopped **before** they execute. |

> **Important Note:** Intent Confusion is caught **even when the human never enabled Plan Mode**, because Interleave checks the **gap between prompt intent and real system side effects** outside the model—and stays completely silent on normal, aligned prompts.

### Try the Live Intent-Confusion Demo

```bash
interleave demo intent
# Or inside `npx interleave`, type: /demo-intent
```

---

## Protecting Against Data Corruption & Trace Deletion

### The Problem
If a company deploys Claude Code + Interleave on developer machines, what stops a rogue agent, attacker, or insider from **corrupting a trace file**, **deleting a session log**, or **wiping the entire `.interleave/` storage directory**?

### 4-Layer Tamper-Proof & Deletion-Resistant Defense

| Layer | Threat Stopped | How Interleave Solves It |
|---|---|---|
| **1. Preflight Self-Protection** | Agent tries `rm -rf .interleave`, `truncate`, `shred`, or `> ledger.jsonl` | Runoscope's Rust policy guard (`engine/src/policy.rs`) blocks any command targeting `.interleave`, `.interleave-vault`, `.runoscope`, or `ledger.jsonl` **before execution**. |
| **2. Per-Trace Hash Chain + Ed25519** | 1-byte edit or mid-file corruption | Every trace event chains `prev_hash -> hash` (SHA-256) and is sealed with a detached **Ed25519 receipt**. |
| **3. Cross-Session Hash-Chained Ledger + Shadow Vault (`0444`)** | Deleting a trace file or wiping `.interleave/` completely | Every finalized session appends a monotonically numbered (`seq #1, #2, #3...`), hash-chained entry to `ledger.jsonl` and replicates the trace + receipt into an **independent out-of-workspace shadow vault** (`~/.interleave-vault/` or `INTERLEAVE_VAULT_DIR`) sealed **read-only (`chmod 0444`)**. Running `interleave integrity --recover` detects missing sequence numbers, corrupted hashes, or wiped folders and **automatically restores clean copies**. |
| **4. Enterprise WORM / Remote Mirror** | Admin / root wiping the entire laptop disk | Set `INTERLEAVE_MIRROR_URL` (with optional `INTERLEAVE_MIRROR_TOKEN`) or mount `INTERLEAVE_VAULT_DIR` on write-once (WORM / S3 Object Lock) company storage. Signed ledger checkpoints stream off-machine immediately so even a full disk wipe leaves provable evidence and exact sequence gaps. |

### Try the Live Corruption & Deletion Recovery Demo

```bash
interleave demo corruption
interleave integrity --recover
# Or inside `npx interleave`, type: /demo-corruption or /integrity
```

---

## Defending Against Skill-Based Phishing & Poisoned Skills

### The Problem
Installing third-party agent skills (`SKILL.md`, `.cursorrules`, `CLAUDE.md`, `.mdc`) opens a supply-chain attack surface: a poisoned skill—or a clean skill silently corrupted later ("rug-pull")—can hide invisible Unicode prompt injections, steal `.env` / `~/.ssh/id_rsa`, exfiltrate secrets, or run `curl | bash`.

### How Interleave Stops It
- **6-Category Skill Firewall (`interleave skill-scan`)**: Detects hidden zero-width/BiDi/Unicode-tag characters, stealth prompt injections (*"ignore previous instructions"*, *"do not tell the user"*), credential harvesting, external exfiltration (`curl -X POST`, webhooks), and destructive shell payloads.
- **Cryptographic Skill Pinning (`interleave skill-scan --pin`)**: Pins SHA-256 digests of clean skills in `skills.lock.json`. Any post-install tampering immediately triggers `RUG_PULL` quarantine before execution.
- **Runtime Backstop**: Intent Confusion + Strict Policy Guard + Secret Auto-Redaction catch any unrequested side effects even if a novel prompt slips past static checks.

```bash
interleave demo phishing
interleave skill-scan --pin
# Or inside `npx interleave`, type: /demo-skill-phishing or /skill-scan
```

---

## Per-Call Token, Latency & Cost Benchmarking

Every live prompt turn inside `npx interleave` is automatically benchmarked (`benchmarks.jsonl`) and inspectable via `interleave bench` (or `/bench`):

- **Per-call telemetry**: `PromptTokens`, `ContextTokens`, `OutputTokens`, `TotalTokens`, `LatencyMs` (`avg`, `p50`, `p95`), `AuditOverheadMs`, and `EstCostUSD`.
- **Zero-LLM-Token Auditing**: All Interleave security checks run natively in **Rust + Go** (`~1–2ms` overhead, **0 extra LLM tokens**), saving `~1.4x + 350` tokens per call compared to LLM-as-a-Judge wrappers.
- **Built-in Optimization Engine**: Automatically flags bloated skills (`>1,500` tokens/call), quantifies prompt-caching + lazy-skill savings (~75% of repeated context), and uses `<1ms` diff-only deltas instead of full-file re-reads.

```bash
interleave bench          # View your real recorded calls (or demo table if empty)
interleave demo bench     # View sample multi-agent token & optimization benchmark
```

---

## Repository Layout

```text
interleave/
├── frontend/          # Production web frontend (React 19, TypeScript, Vite, Motion)
├── tui/               # Terminal UI, embedded Browser OAuth & real-time diff engine (Go)
├── cli/               # npm CLI entry point (`npx interleave` / `interleave`)
├── engine/            # Runoscope flight recorder, guard, MCP proxy & Ed25519 signer (Rust)
├── analysis/          # Timing study, frozen scorer, datasets & Python test suite (uv)
├── docs/              # Demo prompt runbook, PDF generator, guides, slides & research docs
├── Makefile           # Unified build, test, web, and CLI targets
└── package.json       # Root npm scripts (`npx interleave`, `npm run web`)
```

---

## Prerequisites

- **Node.js** `>= 18` & `npm` (for the web frontend and CLI wrapper)
- **Go** `>= 1.24` (to build `tui/`)
- **Rust** stable toolchain with Cargo (to build `engine/`)
- **Python 3.13** & **[uv](https://docs.astral.sh/uv/)** (for `analysis/` and PDF generation)
- **Git**

---

## Installation & Build

Clone the repository and build all components in one command:

```bash
git clone https://github.com/karmatheHacker/interleave-.git
cd interleave-

# Install frontend + root CLI dependencies
npm install
npm --prefix frontend ci

# Build Rust engine, Go terminal UI binary, and production web bundle
make build

# Optional: link `interleave` globally so it works from ANY folder on your machine
cd cli && npm link && cd ..
```

---

## Running the Project

### 1. Launch the Terminal UI (works in any coding workspace)

```bash
# From this repo (or anywhere after `npm link`)
npx interleave
```

Inside the terminal UI:
1. Select **`login`** (or type `/login`) to authenticate with **Antigravity** (or any coding agent) via your browser.
2. Prompt normally—your agent operates directly in the active workspace while Interleave records and signs every turn.
3. Type **`/`** to open the command palette, or press **`tab`** to switch between `prompt`, `home`, `login`, `commands`, `agents`, and `sessions`.

### 2. Run Merged CLI Subcommands Directly

```bash
# Built-in live demo scenarios (work in any folder)
interleave demo intent               # Catch intent confusion (no Plan Mode, scope drift, DB & external calls)
interleave demo corruption           # Catch trace corruption & deletion + auto-recover from sealed vault
interleave demo phishing             # Catch skill-based phishing (hidden Unicode, exfil, rug-pull)
interleave demo bench                # Show per-call token, latency, cost & optimization benchmarks
interleave demo hallucination        # Catch a coding agent hallucinating a fix & fake tests
interleave demo audit                # Full external workspace (./..) audit + diff + redaction + PDF
interleave demo tamper               # Prove 1-byte trace tampering is rejected by hash chain & Ed25519
interleave demo guard                # Prove strict guard blocks dangerous commands preflight
interleave demo secret               # Prove automatic secret scanning & redaction
interleave demo all                  # Run all demonstrations back-to-back

# Core Runoscope & Interleave operations
interleave record -- <agent-cmd>     # Record any coding agent into a hash-chained trace
interleave guard --mode strict -- <cmd>
interleave verify                    # Verify SHA-256 hash chain on latest session
interleave receipt                   # Create & verify Ed25519 receipt
interleave summary                   # Print trace summary
interleave replay --metadata         # Replay captured output with timestamps
interleave diff                      # Compare the two most recent sessions
interleave gate                      # Run CI safety gate check
interleave report                    # Generate interactive HTML timeline
interleave pdf                       # Generate Audit PDF report
interleave mcp-proxy -- <mcp-server> # Audit MCP JSON-RPC traffic for IDE agents
interleave inspect --demo            # Run Interleave frozen timing triage demo
interleave integrity --recover       # Audit hash-chained ledger & recover corrupted/deleted traces
interleave skill-scan [dir] [--pin]  # Scan installed skills for phishing/injection & pin SHA-256 hashes
interleave bench [--demo]            # View per-call token, latency, cost & optimization benchmarks
interleave stats                     # Display held-out evaluation benchmarks (750 sessions)
```

### 3. Run the Web Frontend Locally

```bash
npm run web
# Opens at http://localhost:5173
```

---

## Running Tests

Run the full cross-language verification suite (Rust + Go + Python):

```bash
make test
```

Or individually:

```bash
make engine-test     # Rust flight recorder, guard, receipt & hash-chain tests
make tui-test        # Go TUI alignment, scrolling, browser OAuth & auto-audit tests
make analysis-test   # Python timing parser, metric & paired-review tests
```

---

## Hosting the Web Frontend

The `frontend/` directory is a pure static Vite + React 19 production bundle with zero backend server required for hosting.

### Build for production

```bash
cd frontend
npm ci
npm run build
# Static assets are output to frontend/dist/
```

### Deploy on Vercel / Netlify / Cloudflare Pages

| Setting | Value |
|---|---|
| **Root Directory** | `frontend` |
| **Build Command** | `npm run build` |
| **Output Directory** | `dist` |
| **Node Version** | `20` or `22` |

> **Font licensing note before public hosting:** Check `frontend/README.md` regarding the custom display fonts in `frontend/public/assets/fonts/` and swap `--font-display` / `--font-tagline` in `frontend/src/index.css` if deploying publicly without commercial font licenses.

---

## Live Demo Runbook

See [docs/DEMO_PROMPTS.md](docs/DEMO_PROMPTS.md) for the complete presenter script, copy-paste prompts, and external-workspace walkthroughs.
