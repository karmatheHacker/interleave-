"""Offline replay of the matched cases from the sealed routing experiment."""

import csv
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path

from frozen import A, B
from lane import CANARY


ROOT = Path(__file__).resolve().parent


def replay_data(root=ROOT):
    """Compact identical observations, keeping both CSV line references per arm."""
    report = json.loads((root / "extension.json").read_text(encoding="utf8"))[
        "controls"
    ]
    data = (root / "dataset.csv").read_bytes().replace(b"\r\n", b"\n")
    if (
        not report["synthetic"]
        or sha256(data).hexdigest() != report["sha256"]
        or not data.startswith(("# " + CANARY + "\n").encode())
    ):
        raise ValueError("Expected the verified synthetic routing dataset")

    records = {}
    rows = csv.DictReader(io.StringIO(data.decode().split("\n", 1)[1]))
    for row in rows:
        # line_num includes the CSV header. Add the skipped canary line.
        row["line"] = rows.line_num + 1
        padded = row["scenario"] == "F"
        outside = row["changed_without_override"] == "1"
        records.setdefault(row["pair"], {})[padded, outside] = row

    pairs = []
    for group in records.values():
        # Bind A/B once by unpadded CSV order. Changing clocks keeps the same
        # router in each position, even when the F rows appear in reverse order.
        autonomous, override = group[False, False], group[False, True]
        first = override["line"] < autonomous["line"]
        modes = []
        for padded in (False, True):
            direct, card = group[padded, False], group[padded, True]
            for key in (
                "decision_call",
                "gap_ms",
                "runtime_ms",
                "input_chars",
                "timestamp",
            ):
                if direct[key] != card[key]:
                    raise ValueError("Expected matched observations")
            modes.append(
                dict(
                    gaps=json.loads(card["gap_ms"]),
                    lines=[group[padded, who]["line"] for who in (first, not first)],
                    read=card["earliest_visible_at"],
                    action=direct["earliest_visible_at"],
                )
            )
        pairs.append(
            dict(
                outside="A" if first else "B",
                call=int(override["decision_call"]),
                chars=json.loads(override["input_chars"]),
                modes=modes,
            )
        )
    if len(pairs) != report["pairs"] or any(len(g) != 4 for g in records.values()):
        raise ValueError("Incomplete synthetic cases")
    return dict(
        pairs=pairs,
        calls=2 * report["jobs"],
        padding=report["padded_ms"] / 1000,
        fit=[A, B],
    )


def icon(path):
    return (
        '<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" '
        'fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" '
        f'stroke-linejoin="round"><path d="{path}"/></svg>'
    )


def headpiece():
    """Two mirrored sprigs flank a small compass rose above the instrument."""
    sprig = """
      <path d="M17 0C45 -14 54 13 93 0Q108 -5 125 0M26 -3Q39 0 51 9
        M60 2Q78 4 91 -9M38 -3Q47 -8 57 -8M85 2Q94 3 101 9"/>
      <g fill="currentColor" stroke="none">
        <path d="M21 -2Q28 -12 37 -10Q33 -5 21 -2M32 -3Q42 -10 54 -14Q48 -5 32 -3
          M35 0Q36 6 54 10Q41 1 35 0M53 1Q58 -6 71 -6Q65 0 53 1
          M54 1Q63 9 75 11Q63 0 54 1M75 0Q88 -16 99 -15Q88 -6 75 0
          M87 2Q92 8 106 10Q97 2 87 2M98 -1Q109 -7 117 -6Q111 -2 98 -1"/>
        <circle cx="58" cy="-8" r="1.5"/><circle cx="80" cy="11" r="1.1"/>
        <path d="M125 0l5 -2 5 2 -5 2z"/>
      </g>"""
    return f"""
    <div class="lab-headpiece" aria-hidden="true">
      <svg viewBox="-136 -19 272 38" fill="none" stroke="currentColor" stroke-width=".85">
        {sprig}<g transform="scale(-1 1)">{sprig}</g>
        <circle r="9.5"/><circle r="13" stroke-dasharray=".9 3.64"/>
        <path d="M-7 -7L7 7M-7 7L7 -7"/>
        <path d="M0 -18Q1 -1 17 0Q1 1 0 18Q-1 1 -17 0Q-1 -1 0 -18" fill="currentColor"/>
      </svg>
    </div>"""


def flower(trace):
    """The same two pressed flowers label the traces and their answers."""
    count, shape = {
        "a": (6, "M0 -2Q-5 -8 0 -16Q5 -8 0 -2Z"),
        "b": (9, "M0 -2C-8 -13 5 -18 0 -2Z"),
    }[trace]
    petals = "".join(
        f'<path transform="rotate({360 * i // count})" d="{shape}"/>'
        for i in range(count)
    )
    return (
        '<svg class="lab-flower" aria-hidden="true" viewBox="-18 -18 36 36" '
        'stroke="currentColor" stroke-width="1.1" fill="currentColor" fill-opacity=".25">'
        f'{petals}<circle r="2.5" fill-opacity="1"/></svg>'
    )


def render():
    """A self-contained fragment. site.py inlines the stylesheet and script."""
    data = replay_data()
    first = data["pairs"][0]
    total = len(data["pairs"])
    options = "".join(
        f'<option value="{i}">Pair {i:03d}</option>' for i in range(1, total + 1)
    )
    calls = data["calls"]
    gap = first["modes"][0]["gaps"][first["call"] - 1] / 1000
    payload = escape(json.dumps(data, separators=(",", ":")), quote=False)
    return f"""
<div class="lab-panel" id="lab-panel" role="group" aria-label="Synthetic routing experiment">
  <template id="lab-data">{payload}</template>
  <p id="lab-static">In pair 001, both routers paused for {gap:.3f} seconds
    before call {first["call"]}. Only the job record shows that a third party
    changed trace {first["outside"]}’s route. All {total} pairs have matching gaps
    and input lengths by design. Enable JavaScript to replay the cases.</p>
  <div id="lab-live" hidden>
    {headpiece()}
    <div class="lab-bar">
      <div class="lab-pair">
        <label class="lab-select">
          <select id="lab-pair" aria-label="Select a simulated pair">{options}</select>
          {icon("m5 8 5 5 5-5")}
        </label>
        <span>of {total}</span>
      </div>
      <span class="lab-scale">Gap before each call · seconds</span>
      <button type="button" id="lab-pad" aria-pressed="false"
         aria-label="Pad both +{data["padding"]:g} s in total per trace">
        <span class="lab-switch" aria-hidden="true"></span>
        <span>Pad both <b>+{data["padding"]:g} s</b></span>
      </button>
    </div>
    <div class="lab-board">
      <div class="lab-chart">
        <div class="lab-axis" aria-hidden="true">
          <span class="lab-ink-a">{flower("a")}A</span><span>12</span><span>6</span>
          <span>0</span><span>6</span><span>12</span><span class="lab-ink-b">{flower("b")}B</span>
        </div>
        <div id="lab-plot">
          <svg id="lab-traces" viewBox="0 -18 960 36" preserveAspectRatio="none"
              aria-hidden="true" fill="none" stroke="currentColor">
            <path class="lab-grid" d="M0 -12H960M0 -6H960M0 0H960M0 6H960M0 12H960"/>
            <path class="lab-grid" id="lab-guides"/>
            <g id="lab-strokes"></g>
          </svg>
          <div id="lab-ruler" aria-hidden="true"></div>
          <span id="lab-source-a" class="lab-source lab-ink-a" aria-hidden="true" hidden></span>
          <span id="lab-source-b" class="lab-source lab-ink-b" aria-hidden="true" hidden></span>
          <div id="lab-marker" aria-hidden="true">
            <svg class="lab-compass" viewBox="-36 -36 72 72" stroke="currentColor" fill="none">
              <circle r="33" stroke-dasharray="1 4.18" stroke-width="3"/>
              <circle r="27" stroke-width=".6"/>
              <path d="M-35 0H35M0 -35V35M-19 -19L19 19M-19 19L19 -19" stroke-width=".5"/>
            </svg>
            <i class="lab-dot lab-ink-a"></i>
            <i class="lab-dot lab-ink-b"></i>
            <span id="lab-number"></span>
          </div>
          <span class="lab-sr" id="lab-description">The upper trace A and lower trace B
            show the seconds before each call, mirrored about zero. Each dot represents one call.
            The adjusted gap subtracts the estimated time to write the input.</span>
          <input type="range" min="1" max="{calls}" step="1" id="lab-seek"
            aria-label="Inspect call in both traces" aria-describedby="lab-description lab-help">
        </div>
      </div>
      <div class="lab-inspector">
        <div class="lab-call">
          <span id="lab-count"></span>
          <strong id="lab-action"></strong>
        </div>
        <dl>
          <div><dt>Gap</dt><dd id="lab-gap"></dd></div>
          <div><dt>Input</dt><dd id="lab-size"></dd></div>
          <div><dt>Adjusted gap</dt><dd id="lab-score"></dd></div>
        </dl>
        <span class="lab-caption">Same readings for A and B</span>
      </div>
    </div>
    <div class="lab-controls">
      <div class="lab-transport">
        <button type="button" id="lab-prev" aria-label="Previous call">{icon("M5 4v12m10 0L7 10l8-6z")}</button>
        <button type="button" id="lab-play">
          {icon("M5 3l11 7-11 7z")}{icon("M6 4v12m8-12v12")}<span>Replay</span>
        </button>
        <button type="button" id="lab-next" aria-label="Next call">{icon("M15 4v12M5 16l8-6-8-6z")}</button>
      </div>
      <span id="lab-help">Drag across the traces or use the arrow keys. Replay steps through calls at a fixed pace.</span>
      <button type="button" id="lab-decision">
        {icon("M1 10h5m8 0h5M10 1v5m0 8v5M3 10a7 7 0 1 0 14 0 7 7 0 1 0-14 0")}
        <span></span>
      </button>
    </div>
    <div id="lab-ask" class="lab-answer">
      <h3 id="lab-question" tabindex="-1">Which trace followed the <em>outside instruction?</em></h3>
      <div class="lab-choices" role="group" aria-labelledby="lab-question">
        <button type="button" id="lab-a" class="lab-ink-a">{flower("a")}Trace A</button>
        <button type="button" id="lab-b" class="lab-ink-b">{flower("b")}Trace B</button>
        <button type="button" id="lab-tie">
          {icon("M14 2A8.5 8.5 0 1 0 18 14 8.5 8.5 0 0 1 14 2ZM14 6v5m-2.5 -2.5h5")}
          Can’t tell</button>
      </div>
    </div>
    <div id="lab-result" hidden>
      <div class="lab-answer">
        <div>
          <h3 id="lab-verdict" tabindex="-1" aria-describedby="lab-why"></h3>
          <p id="lab-why"></p>
        </div>
        <button type="button" id="lab-again">Next pair {icon("M2 10h16m-6-6 6 6-6 6")}</button>
      </div>
      <div class="lab-evidence">
        <div class="lab-record lab-ink-a" id="lab-case-a"></div>
        <div class="lab-record lab-ink-b" id="lab-case-b"></div>
        <div class="lab-test">
          <button type="button" id="lab-remove"><span>Remove priority</span>
            {icon("m4 10 4 4 8-9")}</button>
          <p id="lab-outcome" role="status"></p>
        </div>
      </div>
    </div>
    <span class="lab-sr" id="lab-status" role="status"></span>
  </div>
</div>"""
