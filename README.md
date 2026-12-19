# Interleave

**Built for the ContextCon Hackathon** · Real-time cryptographic flight recorder, policy guard, and timing triage platform for AI coding agents.

---

## Overview

Modern AI coding agents (**Antigravity**, **Codex**, **Gemini CLI**, **Claude Code**, **OpenCode**, **Aider**, **Goose**, **Cline**, **Cursor**) can edit code, run shell commands, and invoke MCP tools faster than a developer can inspect every step. Reviewing only the final diff leaves critical blind spots:

- Did the agent actually modify the file it claimed to fix, or did it hallucinate?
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
- **Automatic Risk & Hallucination Alerts**: Alerts appear only when something genuinely requires attention—a secret leak (auto-redacted before writing the trace), a policy block, a read-only violation, a claim-vs-diff hallucination, a tampered hash chain, or an anomalous timing pause (`>= 16.45s`).
- **46 Unified `/` Commands**: Type `/` anywhere inside the TUI to filter and run every Antigravity, Runoscope, and Interleave operation—including live `/demo-hallucination`, `/demo-audit`, `/tamper-test`, `/secret-test`, `/guard-test`, `/verify`, `/receipt`, `/diff`, `/gate`, `/report` (HTML timeline), and `/pdf` (Audit PDF).
- **MCP Proxy for IDE Agents**: Wrap any MCP stdio server (`interleave mcp-proxy -- <server>`) to audit tool calls for Cursor, Windsurf, Cline, and VS Code.
- **Interactive Web Frontend (`frontend/`)**: Smooth editorial presentation of the held-out timing results, sensor/evasion charts, and interactive benchmark explorer.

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
