# How to Create PDFs in This Project

This project generates PDFs natively in Python using **ReportLab** (`reportlab==4.4.9`) via `uv run --script`. You do **not** need LaTeX, Pandoc, or a headless browser installed.

There are **two** ways to create PDFs:

---

## 1. Generate Runoscope Guides & Trace Audit PDFs (`runoscope-guide/make_pdf.py`)

`runoscope-guide/make_pdf.py` is a self-contained PEP 723 script (`# /// script`) that `uv` runs automatically in an isolated environment.

### A. Build the Complete Guide & Demo Playbook PDF

Creates a clean, multi-page PDF explaining the full Runoscope external-workspace process, verification checklist, and live demo flow:

```bash
uv run --script runoscope-guide/make_pdf.py --guide \
  --out runoscope-guide/out/runoscope-external-agent-guide.pdf
```

### B. Turn ANY Runoscope `.runo.jsonl` Trace into an Audit PDF

Pass any `.runo.jsonl` capture from any external coding workspace (plus optional Ed25519 `receipt.json` and Interleave `review.json`):

```bash
uv run --script runoscope-guide/make_pdf.py \
  --trace /path/to/trace.runo.jsonl \
  --receipt /path/to/receipt.json \
  --review /path/to/review.json \
  --out runoscope-guide/out/trace-audit-report.pdf
```

Only `--trace` is required (`--receipt` and `--review` are optional). The generated PDF automatically includes:
- **Run summary card**: Run ID, detected agent, capture mode, working directory / repo root, start & end UTC timestamps, exit code, duration, and event count.
- **Integrity & verification section**: Live SHA-256 hash-chain verification (`VALID` / `INVALID`), file SHA-256 digest, final event hash, and Ed25519 receipt signature details (when `--receipt` is provided).
- **Security & Git impact**: Risk counts (total / high / critical), policy findings list, and changed files + diff preview captured by Runoscope.
- **Interleave timing flags** (when `--review` is provided): Call index, gap duration, length-adjusted residual, cutoff, and nearby Runoscope process events.
- **Event timeline table**: Sequence number, UTC timestamp, event kind, and sanitized payload summary.

### C. Customize the PDF Layout or Content

Open [make_pdf.py](make_pdf.py):
- Colors & typography live in the constants at the top (`INK`, `SLATE`, `TEAL`, `RUST`, `SAND`, `RULE`).
- Page size defaults to US Letter (`letter`) with header/footer page numbers drawn by `draw_chrome()`.
- ReportLab uses `SimpleDocTemplate` + flowables (`Paragraph`, `Table`, `Preformatted`, `Spacer`, `PageBreak`), so adding a new section is just appending flowables to `story`.

---

## 2. Rebuild the Main Research Report & One-Page Card PDFs (`paper.py`)

The main repository already includes [paper.py](../paper.py), which builds:
- `paper/report.pdf` — Full technical report with embedded Matplotlib figures
- `paper/card.pdf` — One-page operational field card

Run from the repository root:

```bash
uv run --script paper.py
```

Both scripts rely only on local files (no LLM API calls, no internet access needed once `uv` has cached `reportlab`).

---

## 3. Alternative: Print Runoscope's HTML Timeline to PDF

Every trace can also be rendered to a self-contained HTML timeline with search and filters:

```bash
runoscope report /path/to/trace.runo.jsonl -o /path/to/timeline.html
```

Open `timeline.html` in any browser and use **Print → Save as PDF** if you want a visual snapshot of the interactive HTML report.
