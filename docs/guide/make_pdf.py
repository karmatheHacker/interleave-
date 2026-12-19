# /// script
# requires-python = ">=3.11"
# dependencies = ["reportlab==4.4.9"]
# ///
"""Generate Runoscope PDFs:
1. --guide : Full external coding agent guide & demo playbook PDF.
2. --trace : Audit PDF directly from any .runo.jsonl trace (+ optional receipt & review JSON).

Examples:
    uv run --script runoscope-guide/make_pdf.py --guide
    uv run --script runoscope-guide/make_pdf.py \
        --trace /path/to/session.runo.jsonl \
        --receipt /path/to/session.receipt.json \
        --out runoscope-guide/out/trace-audit.pdf
"""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
from html import escape
import json
from pathlib import Path
import shutil
import subprocess
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
DEFAULT_OUT = HERE / "out"

INK = colors.HexColor("#16232B")
SLATE = colors.HexColor("#475B66")
TEAL = colors.HexColor("#0F6A62")
TEAL_BG = colors.HexColor("#EAF4F3")
RUST = colors.HexColor("#9B3D24")
RUST_BG = colors.HexColor("#FBF0EC")
SAND = colors.HexColor("#F6F4EF")
RULE = colors.HexColor("#D2DCDF")


def build_styles():
    base = getSampleStyleSheet()
    return {
        "eyebrow": ParagraphStyle(
            "Eyebrow",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=TEAL,
            spaceAfter=4,
        ),
        "title": ParagraphStyle(
            "TitleMain",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=21,
            leading=25,
            textColor=INK,
            alignment=0,
            spaceAfter=6,
        ),
        "subtitle": ParagraphStyle(
            "Subtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10.5,
            leading=15,
            textColor=SLATE,
            spaceAfter=14,
        ),
        "h2": ParagraphStyle(
            "H2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=17,
            textColor=INK,
            spaceBefore=14,
            spaceAfter=6,
        ),
        "h3": ParagraphStyle(
            "H3",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=TEAL,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=14,
            textColor=INK,
            spaceAfter=6,
        ),
        "small": ParagraphStyle(
            "Small",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.2,
            leading=11.5,
            textColor=SLATE,
        ),
        "cell": ParagraphStyle(
            "Cell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.3,
            leading=11.5,
            textColor=INK,
        ),
        "cell_bold": ParagraphStyle(
            "CellBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.3,
            leading=11.5,
            textColor=INK,
        ),
        "code": ParagraphStyle(
            "CodeBlock",
            parent=base["Code"],
            fontName="Courier",
            fontSize=8.0,
            leading=11.0,
            textColor=INK,
            backColor=SAND,
            borderPadding=7,
            leftIndent=4,
            rightIndent=4,
            spaceBefore=3,
            spaceAfter=8,
        ),
        "callout": ParagraphStyle(
            "Callout",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=13.5,
            textColor=INK,
            backColor=TEAL_BG,
            borderPadding=8,
            spaceBefore=4,
            spaceAfter=8,
        ),
    }


def make_chrome(header_title: str):
    def draw(canvas, doc):
        canvas.saveState()
        w, h = letter
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.6)
        canvas.line(doc.leftMargin, h - 0.55 * inch, w - doc.rightMargin, h - 0.55 * inch)
        canvas.line(doc.leftMargin, 0.58 * inch, w - doc.rightMargin, 0.58 * inch)
        canvas.setFont("Helvetica", 7.8)
        canvas.setFillColor(SLATE)
        canvas.drawString(doc.leftMargin, h - 0.45 * inch, header_title)
        canvas.drawRightString(
            w - doc.rightMargin,
            h - 0.45 * inch,
            datetime.now().strftime("%Y-%m-%d"),
        )
        canvas.drawString(
            doc.leftMargin,
            0.42 * inch,
            "Runoscope · Portable Flight Recorder for AI Coding Agents",
        )
        canvas.drawRightString(w - doc.rightMargin, 0.42 * inch, f"Page {doc.page}")
        canvas.restoreState()

    return draw


def styled_table(rows, col_widths, header_bg=TEAL):
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("GRID", (0, 0), (-1, -1), 0.45, RULE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SAND]),
            ]
        )
    )
    return table


def bullets(items: list[str], st):
    return ListFlowable(
        [ListItem(Paragraph(item, st["body"]), leftIndent=12) for item in items],
        bulletType="bullet",
        leftIndent=14,
        spaceBefore=2,
        spaceAfter=6,
    )


def find_runoscope(override: Path | None) -> Path | None:
    if override and override.is_file():
        return override.resolve()
    candidates = [
        REPO_ROOT / "engine" / "target" / "release" / "runoscope",
        REPO_ROOT / "engine" / "target" / "debug" / "runoscope",
    ]
    for c in candidates:
        if c.is_file():
            return c.resolve()
    found = shutil.which("runoscope")
    return Path(found).resolve() if found else None


def generate_guide_pdf(out_path: Path):
    st = build_styles()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        leftMargin=0.72 * inch,
        rightMargin=0.72 * inch,
        topMargin=0.78 * inch,
        bottomMargin=0.78 * inch,
        title="Runoscope External Coding Agent Guide",
    )
    W = letter[0] - doc.leftMargin - doc.rightMargin
    story = []

    story.append(Paragraph("RUNOSCOPE FIELD GUIDE & DEMO PLAYBOOK", st["eyebrow"]))
    story.append(
        Paragraph("Running Runoscope on Any External Coding Agent", st["title"])
    )
    story.append(
        Paragraph(
            "How to record, guard, verify, inspect, and demonstrate Runoscope in any external "
            "coding workspace—for CLI agents (Codex, Claude Code, Gemini CLI, Aider, OpenCode, Goose) "
            "and IDE/MCP agents (Cursor, Windsurf, Cline, VS Code)—plus how to generate PDF audit reports.",
            st["subtitle"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1, color=TEAL, spaceAfter=10))

    # Section 1
    story.append(Paragraph("1. One-Time Global Setup", st["h2"]))
    story.append(
        Paragraph(
            "Build Runoscope once and place it on your PATH so you can invoke <b>runoscope</b> "
            "from any external repository on your machine:",
            st["body"],
        )
    )
    story.append(
        Preformatted(
            "cargo install --path /path/to/interleave/runoscope --locked\n"
            "runoscope doctor\n"
            "runoscope agents --versions",
            st["code"],
        )
    )
    story.append(
        Paragraph(
            "<b>runoscope agents</b> scans your PATH and prints which coding agent CLIs are available "
            "(Codex, Claude Code, OpenCode, Aider, Goose, Gemini CLI, Cline, Cursor).",
            st["body"],
        )
    )

    # Section 2
    story.append(
        Paragraph("2. Running Runoscope in Any External Coding Workspace", st["h2"])
    )
    story.append(Paragraph("Path A — Terminal / CLI Coding Agents (record & guard)", st["h3"]))
    story.append(
        Paragraph(
            "Navigate into any external repository (or pass <b>--repo /path/to/workspace</b> from outside) "
            "and place the agent command after <b>--</b>. Add <b>--pty</b> for interactive terminal agents "
            "and increase <b>--timeout-seconds</b> for long sessions (PTY defaults to 300 s).",
            st["body"],
        )
    )
    story.append(
        Preformatted(
            "cd /path/to/external-workspace\n\n"
            "# Interactive terminal coding agents\n"
            "runoscope record --pty --timeout-seconds 3600 -- codex\n"
            "runoscope record --pty --timeout-seconds 3600 -- claude\n"
            "runoscope record --pty --timeout-seconds 3600 -- gemini\n"
            "runoscope record --pty --timeout-seconds 3600 -- aider\n\n"
            "# Run from outside the workspace using --repo\n"
            "runoscope record --repo /path/to/external-workspace -o /tmp/run.runo.jsonl -- \\\n"
            "  codex exec \"fix the failing test\"\n\n"
            "# Active policy enforcement (observe | warn | strict)\n"
            "runoscope init-policy\n"
            "runoscope guard --mode strict --policy runoscope.policy.json --pty -- codex",
            st["code"],
        )
    )

    story.append(Paragraph("Path B — GUI / IDE Coding Agents via MCP Proxy (mcp-proxy)", st["h3"]))
    story.append(
        Paragraph(
            "For GUI editors (Cursor, Windsurf, Cline, VS Code, Claude Desktop), wrap each MCP stdio "
            "server command in the IDE's MCP configuration with <b>runoscope mcp-proxy</b>. Runoscope "
            "forwards stdin/stdout JSON-RPC traffic transparently while recording every tool call, "
            "timestamp, policy check, and secret scan into a hash-chained <b>.runo.jsonl</b> trace.",
            st["body"],
        )
    )
    story.append(
        Preformatted(
            "runoscope mcp-proxy -o /path/to/traces/mcp.runo.jsonl -- \\\n"
            "  npx -y @modelcontextprotocol/server-filesystem /path/to/external-workspace",
            st["code"],
        )
    )

    # Section 3
    story.append(Paragraph("3. How Can I Tell? Verification & Inspection Checklist", st["h2"]))
    story.append(
        Paragraph(
            "Every run writes a portable <b>.runo.jsonl</b> file (default: "
            "<i>.runoscope/runs/record-&lt;uuid&gt;.runo.jsonl</i>). Use these commands to prove "
            "capture completeness, integrity, code changes, and safety:",
            st["body"],
        )
    )
    check_rows = [
        ["Question", "Command", "What confirms it"],
        [
            Paragraph("Did it capture the run?", st["cell_bold"]),
            Paragraph("runoscope summary &lt;trace&gt; --json", st["cell"]),
            Paragraph(
                "Shows run_id, detected agent, event count, exit code, risks, and changed_files.",
                st["cell"],
            ),
        ],
        [
            Paragraph("Was anything tampered with?", st["cell_bold"]),
            Paragraph("runoscope verify &lt;trace&gt;", st["cell"]),
            Paragraph(
                "Prints <b>hash chain: valid</b> and the final SHA-256 receipt + file digest.",
                st["cell"],
            ),
        ],
        [
            Paragraph("Can I prove who recorded it?", st["cell_bold"]),
            Paragraph(
                "runoscope receipt keygen<br/>runoscope receipt create &lt;trace&gt; --private-key &lt;k&gt;<br/>runoscope receipt verify &lt;trace&gt; &lt;r&gt; --public-key &lt;p&gt;",
                st["cell"],
            ),
            Paragraph(
                "Prints <b>receipt: valid</b> and <b>signature: valid ed25519</b> against the pinned public key.",
                st["cell"],
            ),
        ],
        [
            Paragraph("What changed in Git &amp; stdout?", st["cell_bold"]),
            Paragraph("runoscope report &lt;trace&gt;<br/>runoscope replay &lt;trace&gt; --metadata", st["cell"]),
            Paragraph(
                "Generates a self-contained HTML timeline with git before/after status, full diff, and risk filters.",
                st["cell"],
            ),
        ],
        [
            Paragraph("Does it pass CI / safety gates?", st["cell_bold"]),
            Paragraph("runoscope gate &lt;trace&gt; --max-high 0", st["cell"]),
            Paragraph(
                "Exits 0 only if exit code, timeout, and high/critical risk budgets all pass.",
                st["cell"],
            ),
        ],
    ]
    story.append(styled_table(check_rows, [1.55 * inch, 2.55 * inch, W - 4.10 * inch]))
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            "<b>Scope boundary:</b> Runoscope proves what process output, MCP traffic, policy decisions, "
            "and Git diffs occurred inside the wrapped boundary. It cannot see unlogged internal LLM "
            "prompts or prove human intent by itself (a pause is not a person).",
            st["callout"],
        )
    )

    # Section 4
    story.append(Paragraph("4. How to Create PDF Reports", st["h2"]))
    story.append(
        Paragraph(
            "PDFs are generated locally in Python using <b>ReportLab</b> via <b>uv run --script</b> "
            "(no LaTeX or headless browser required):",
            st["body"],
        )
    )
    story.append(
        Preformatted(
            "# 1. Rebuild this guide PDF\n"
            "uv run --script runoscope-guide/make_pdf.py --guide \\\n"
            "  --out runoscope-guide/out/runoscope-external-agent-guide.pdf\n\n"
            "# 2. Turn ANY .runo.jsonl trace (+ optional receipt & Interleave review) into an Audit PDF\n"
            "uv run --script runoscope-guide/make_pdf.py \\\n"
            "  --trace /path/to/session.runo.jsonl \\\n"
            "  --receipt /path/to/session.receipt.json \\\n"
            "  --review /path/to/review.json \\\n"
            "  --out runoscope-guide/out/trace-audit-report.pdf\n\n"
            "# 3. Rebuild the main project research PDFs (paper/report.pdf & paper/card.pdf)\n"
            "uv run --script paper.py",
            st["code"],
        )
    )

    # Section 5
    story.append(Paragraph("5. End-to-End Live Demonstration Flow (5 Minutes)", st["h2"]))
    story.append(
        bullets(
            [
                "<b>Step 1 — Show agent discovery:</b> Run <i>runoscope doctor</i> and <i>runoscope agents</i> to show installed CLIs.",
                "<b>Step 2 — Record an external git workspace:</b> Point <i>--repo</i> at a separate git repo, let the agent edit a file, then inspect <i>summary</i>, <i>verify</i>, and the generated HTML <i>report</i>.",
                "<b>Step 3 — Sign &amp; break a tampered copy:</b> Generate an Ed25519 keypair, create a receipt, verify it passes, modify one word in a copy, and show both <i>verify</i> and <i>receipt verify</i> reject it immediately.",
                "<b>Step 4 — Show secret redaction &amp; guard mode:</b> Print a synthetic API key (automatically redacted in the trace) and run <i>guard --mode strict</i> against a denied command pattern.",
                "<b>Step 5 — Export a PDF audit report:</b> Run <i>make_pdf.py --trace ... --receipt ...</i> to produce a clean executive PDF.",
                "<b>Step 6 — Optional Interleave timing review:</b> Run <i>make runoscope-demo</i> to show a 25-second pause flagged by Interleave and cross-linked to Runoscope process events.",
            ],
            st,
        )
    )
    story.append(
        Preformatted(
            "# Run Steps 1-5 automatically in an isolated /tmp external workspace:\n"
            "bash runoscope-guide/run_demo.sh",
            st["code"],
        )
    )

    doc.build(
        story,
        onFirstPage=make_chrome("Runoscope External Coding Agent Guide"),
        onLaterPages=make_chrome("Runoscope External Coding Agent Guide"),
    )


def parse_trace(trace_path: Path):
    raw_bytes = trace_path.read_bytes()
    file_sha256 = "sha256:" + hashlib.sha256(raw_bytes).hexdigest()
    events = []
    for line in raw_bytes.decode("utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    if not events:
        raise ValueError(f"Trace file is empty: {trace_path}")

    # Check prev_hash linkage locally
    linkage_ok = events[0].get("prev_hash") == "genesis"
    for prev, cur in zip(events, events[1:]):
        if cur.get("prev_hash") != prev.get("hash"):
            linkage_ok = False
            break

    header = events[0].get("data", {})
    exit_event = next((e for e in reversed(events) if e.get("kind") in ("process.exit", "mcp.proxy.exit")), None)
    diff_event = next((e for e in reversed(events) if e.get("kind") == "git.diff"), None)
    risks = []
    for e in events:
        for r in e.get("risks", []):
            risks.append((e.get("seq"), e.get("kind"), r))

    duration_s = None
    try:
        t0 = datetime.fromisoformat(events[0]["timestamp"].replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(events[-1]["timestamp"].replace("Z", "+00:00"))
        duration_s = (t1 - t0).total_seconds()
    except Exception:
        pass

    return {
        "events": events,
        "file_sha256": file_sha256,
        "final_hash": events[-1].get("hash", ""),
        "linkage_ok": linkage_ok,
        "header": header,
        "exit": exit_event.get("data", {}) if exit_event else {},
        "diff": diff_event.get("data", {}) if diff_event else {},
        "risks": risks,
        "duration_s": duration_s,
    }


def verify_with_cli(cli: Path | None, trace_path: Path, receipt_path: Path | None):
    info = {"cli_verified": None, "receipt_status": None}
    if not cli:
        return info
    try:
        res = subprocess.run(
            [str(cli), "verify", str(trace_path), "--json"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        if res.returncode == 0:
            parsed = json.loads(res.stdout)
            info["cli_verified"] = bool(parsed.get("hash_chain_valid"))
        else:
            info["cli_verified"] = False
    except Exception:
        pass

    if receipt_path and receipt_path.is_file():
        try:
            res = subprocess.run(
                [str(cli), "receipt", "verify", str(trace_path), str(receipt_path)],
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            info["receipt_status"] = (
                "VALID (" + "; ".join(line.strip() for line in res.stdout.splitlines() if line.strip()) + ")"
                if res.returncode == 0
                else "FAILED"
            )
        except Exception:
            pass
    return info


def summarize_event(event: dict) -> str:
    kind = event.get("kind", "")
    data = event.get("data", {})
    if kind == "trace.header":
        agent = data.get("agent", {}).get("display_name", "Unknown")
        return f"Agent: {agent} · mode={data.get('mode')} · capture={data.get('capture', {}).get('mode')}"
    if kind == "policy.preflight":
        return f"allow={data.get('allow')} · mode={data.get('mode', 'default')}"
    if kind == "process.start":
        return f"program={data.get('program')} ({data.get('capture')})"
    if kind in ("process.stdout", "process.stderr", "terminal.output"):
        text = str(data.get("line") or data.get("text") or data.get("chunk") or "").strip()
        return text[:110] + ("..." if len(text) > 110 else "")
    if kind == "process.exit":
        return f"exit_code={data.get('code')} · success={data.get('success')} · timed_out={data.get('timed_out')}"
    if kind in ("git.status.before", "git.status.after"):
        status = (data.get("status_short") or "").strip()
        return status.replace("\n", "; ")[:110] if status else "(clean working tree)"
    if kind == "git.diff":
        files = data.get("changed_files") or []
        return f"{len(files)} changed file(s): " + (", ".join(files[:5]) if files else "none")
    raw = json.dumps(data, ensure_ascii=False)
    return raw[:110] + ("..." if len(raw) > 110 else "")


def generate_trace_pdf(
    trace_path: Path,
    out_path: Path,
    receipt_path: Path | None = None,
    review_path: Path | None = None,
    runoscope_cli: Path | None = None,
):
    st = build_styles()
    parsed = parse_trace(trace_path)
    cli_info = verify_with_cli(find_runoscope(runoscope_cli), trace_path, receipt_path)
    receipt = json.loads(receipt_path.read_text("utf-8")) if receipt_path and receipt_path.is_file() else None
    review = json.loads(review_path.read_text("utf-8")) if review_path and review_path.is_file() else None

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        leftMargin=0.72 * inch,
        rightMargin=0.72 * inch,
        topMargin=0.78 * inch,
        bottomMargin=0.78 * inch,
        title=f"Runoscope Audit Report · {trace_path.name}",
    )
    W = letter[0] - doc.leftMargin - doc.rightMargin
    story = []

    hdr = parsed["header"]
    agent_name = hdr.get("agent", {}).get("display_name", "Unknown")
    cmd_str = " ".join(hdr.get("command") or [])
    chain_ok = cli_info["cli_verified"] if cli_info["cli_verified"] is not None else parsed["linkage_ok"]
    chain_label = "VALID (verified by runoscope CLI)" if cli_info["cli_verified"] is True else (
        "INVALID" if chain_ok is False else "LINKED (prev_hash chain intact)"
    )

    story.append(Paragraph("RUNOSCOPE TRACE AUDIT REPORT", st["eyebrow"]))
    story.append(Paragraph(escape(trace_path.name), st["title"]))
    story.append(
        Paragraph(
            f"Automated evidence report generated from <b>{escape(str(trace_path))}</b>.",
            st["subtitle"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1, color=TEAL, spaceAfter=10))

    # Metadata summary table
    story.append(Paragraph("1. Run Summary", st["h2"]))
    exit_code = parsed["exit"].get("code", "n/a")
    dur = f"{parsed['duration_s']:.2f} s" if parsed["duration_s"] is not None else "n/a"
    changed_files = parsed["diff"].get("changed_files") or []
    meta_rows = [
        ["Field", "Value"],
        [Paragraph("Run ID", st["cell_bold"]), Paragraph(escape(str(hdr.get("run_id", "n/a"))), st["cell"])],
        [Paragraph("Detected Agent", st["cell_bold"]), Paragraph(escape(agent_name), st["cell"])],
        [Paragraph("Mode / Capture", st["cell_bold"]), Paragraph(f"{escape(str(hdr.get('mode')))} / {escape(str(hdr.get('capture', {}).get('mode')))}", st["cell"])],
        [Paragraph("Workspace / Repo", st["cell_bold"]), Paragraph(escape(str(hdr.get("repo_root") or hdr.get("cwd") or "n/a")), st["cell"])],
        [Paragraph("Command", st["cell_bold"]), Paragraph(escape(cmd_str[:220]), st["cell"])],
        [Paragraph("Started (UTC)", st["cell_bold"]), Paragraph(escape(str(hdr.get("started_at", "n/a"))), st["cell"])],
        [Paragraph("Duration / Events", st["cell_bold"]), Paragraph(f"{dur} · {len(parsed['events'])} events · exit={exit_code}", st["cell"])],
        [Paragraph("Risks / Changed Files", st["cell_bold"]), Paragraph(f"{len(parsed['risks'])} risk finding(s) · {len(changed_files)} changed file(s)", st["cell"])],
    ]
    story.append(styled_table(meta_rows, [1.7 * inch, W - 1.7 * inch]))

    # Integrity & cryptographic verification
    story.append(Paragraph("2. Cryptographic Integrity & Receipt", st["h2"]))
    integ_rows = [
        ["Check", "Result"],
        [Paragraph("Hash chain", st["cell_bold"]), Paragraph(escape(chain_label), st["cell"])],
        [Paragraph("Trace file SHA-256", st["cell_bold"]), Paragraph(escape(parsed["file_sha256"]), st["cell"])],
        [Paragraph("Final event hash", st["cell_bold"]), Paragraph(escape(parsed["final_hash"]), st["cell"])],
    ]
    if receipt:
        sig = receipt.get("signature") or {}
        integ_rows.append(
            [
                Paragraph("Receipt signature", st["cell_bold"]),
                Paragraph(
                    f"algorithm={escape(str(sig.get('algorithm', 'unsigned')))} · pubkey={escape(str(sig.get('public_key', 'none'))[:32])}...",
                    st["cell"],
                ),
            ]
        )
        if cli_info["receipt_status"]:
            integ_rows.append(
                [Paragraph("CLI receipt verify", st["cell_bold"]), Paragraph(escape(cli_info["receipt_status"]), st["cell"])]
            )
    story.append(styled_table(integ_rows, [1.7 * inch, W - 1.7 * inch], header_bg=TEAL if chain_ok else RUST))

    # Risks & Git diff
    story.append(Paragraph("3. Security Findings & Git Changes", st["h2"]))
    if parsed["risks"]:
        risk_rows = [["Seq", "Event", "Severity", "Rule / Detail"]]
        for seq, kind, r in parsed["risks"][:25]:
            risk_rows.append(
                [
                    Paragraph(str(seq), st["cell"]),
                    Paragraph(escape(str(kind)), st["cell"]),
                    Paragraph(escape(str(r.get("severity", ""))), st["cell_bold"]),
                    Paragraph(escape(str(r.get("rule") or r.get("message") or r)), st["cell"]),
                ]
            )
        story.append(styled_table(risk_rows, [0.5 * inch, 1.3 * inch, 0.9 * inch, W - 2.7 * inch], header_bg=RUST))
    else:
        story.append(Paragraph("No policy or secret findings were recorded in this trace.", st["body"]))

    if changed_files:
        story.append(
            Paragraph("<b>Changed files:</b> " + escape(", ".join(changed_files)), st["body"])
        )
    diff_text = (parsed["diff"].get("diff") or "").strip()
    if diff_text:
        preview = "\n".join(diff_text.splitlines()[:45])
        if len(diff_text.splitlines()) > 45:
            preview += "\n... (truncated for PDF preview)"
        story.append(Preformatted(preview, st["code"]))
    else:
        story.append(Paragraph("No Git working-tree diff recorded.", st["small"]))

    # Optional Interleave timing review
    if review:
        story.append(Paragraph("4. Interleave Paired Timing Review", st["h2"]))
        story.append(
            Paragraph(
                f"Calls: <b>{review.get('calls')}</b> · Scored gaps: <b>{review.get('gaps')}</b> · "
                f"Flagged pauses: <b>{review.get('flagged')}</b> · Signature: <b>{escape(str(review.get('signature')))}</b>",
                st["body"],
            )
        )
        flags = review.get("flags") or []
        if flags:
            flag_rows = [["Call #", "Timestamp (UTC)", "Gap (s)", "Residual / Cutoff (s)", "Nearby Runoscope Events"]]
            for f in flags:
                nearby = ", ".join(
                    f"#{n['seq']} {n['kind']} ({n['offset_s']:+.3f}s)" for n in f.get("nearby", [])
                ) or "none"
                flag_rows.append(
                    [
                        Paragraph(str(f.get("call_index")), st["cell_bold"]),
                        Paragraph(escape(str(f.get("timestamp"))), st["cell"]),
                        Paragraph(f"{f.get('gap_s', 0):.3f}", st["cell"]),
                        Paragraph(f"{f.get('residual_s', 0):.2f} / {f.get('cutoff_s', 0):.2f}", st["cell"]),
                        Paragraph(escape(nearby), st["cell"]),
                    ]
                )
            story.append(styled_table(flag_rows, [0.55 * inch, 1.55 * inch, 0.7 * inch, 1.3 * inch, W - 4.1 * inch]))
        story.append(Spacer(1, 4))
        story.append(
            Paragraph(
                "Note: actor_type and confidence remain null by design. Timing flags indicate intervals "
                "worth checking against independent delivery or queue records.",
                st["small"],
            )
        )

    # Event timeline table
    sec_num = 5 if review else 4
    story.append(Paragraph(f"{sec_num}. Event Timeline (first {min(len(parsed['events']), 40)} of {len(parsed['events'])})", st["h2"]))
    tl_rows = [["#", "UTC Time", "Kind", "Summary"]]
    for e in parsed["events"][:40]:
        ts = str(e.get("timestamp", ""))
        short_ts = ts.split("T", 1)[1].rstrip("Z")[:12] if "T" in ts else ts
        tl_rows.append(
            [
                Paragraph(str(e.get("seq")), st["cell"]),
                Paragraph(escape(short_ts), st["cell"]),
                Paragraph(escape(str(e.get("kind"))), st["cell_bold"]),
                Paragraph(escape(summarize_event(e)), st["cell"]),
            ]
        )
    story.append(styled_table(tl_rows, [0.4 * inch, 1.0 * inch, 1.45 * inch, W - 2.85 * inch]))

    doc.build(
        story,
        onFirstPage=make_chrome(f"Runoscope Audit Report · {trace_path.name}"),
        onLaterPages=make_chrome(f"Runoscope Audit Report · {trace_path.name}"),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--guide", action="store_true", help="Generate the Runoscope external-agent guide PDF")
    mode.add_argument("--trace", type=Path, help="Generate a trace audit PDF from a .runo.jsonl file")
    parser.add_argument("--receipt", type=Path, help="Optional detached receipt JSON")
    parser.add_argument("--review", type=Path, help="Optional Interleave review.json")
    parser.add_argument("--runoscope", type=Path, help="Optional path to runoscope executable")
    parser.add_argument("--out", type=Path, help="Output PDF path")
    args = parser.parse_args(argv)

    if args.trace:
        out = args.out or (DEFAULT_OUT / f"{args.trace.stem}-audit.pdf")
        generate_trace_pdf(args.trace, out, args.receipt, args.review, args.runoscope)
        print(f"Generated trace audit PDF: {out}")
    else:
        out = args.out or (DEFAULT_OUT / "runoscope-external-agent-guide.pdf")
        generate_guide_pdf(out)
        print(f"Generated guide PDF: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
