"""Build the self-contained research page from published aggregates."""

from html import escape
import json
from pathlib import Path

from release_check import validate

ROOT = Path(__file__).resolve().parent


def support(row):
    return (
        f"{row['sessions']:,} sessions · {row['gaps']:,} gaps · "
        f"{row['positives']:,} positive gaps"
    )


def estimate(row, key, fmt):
    point, ci = row["point"][key], row["ci95"][key]
    if point is None:
        return "<b>NA</b>"
    return (
        f"<b>{point:{fmt}}</b> <small>[{ci['low']:{fmt}}, {ci['high']:{fmt}}]</small>"
    )


def finding(row, rule):
    delta = row["point"]["delta_precision_90"]
    ci = row["ci95"]["delta_precision_90"]
    rows = []
    for score, name in (("gap", "Raw gap"), ("residual", "Adjusted gap")):
        key = score + "_precision_90"
        rows.append(f"""
        <tr><th scope="row">{name}</th>
        <td>{estimate(row, key, ".1%")}
        <span class="track" aria-hidden="true"><i style="width:{row["point"][key]:.3%}"></i></span></td>
        <td>{estimate(row, score + "_auroc", ".3f")}</td></tr>""")
    description = (
        "The original delivery rule includes some automated messages."
        if rule == "primary"
        else "The stricter rule filters additional automated messages and empty instructions."
    )
    return f"""
    <div class="finding {rule}">
      <div class="gain">
        <div class="large">{100 * delta:+.1f}<span> pp</span></div>
        <strong>Change in precision at 90% recall</strong>
        <p>95% interval from {100 * ci["low"]:+.1f} to {100 * ci["high"]:+.1f} percentage points.</p>
      </div>
      <div>
        <table><caption>{support(row)}</caption>
          <thead><tr><th>Score</th><th>Precision</th><th>AUROC</th></tr></thead>
          <tbody>{"".join(rows)}</tbody>
        </table>
        <p class="note">{description}</p>
      </div>
    </div>"""


def tradeoff(cells):
    selected = [c for c in cells if c["family"] == "budget"]
    capped = selected[-1]
    uncapped = next(c for c in cells if c["scenario"] == "padding/length_aware")
    items = []
    for row, label in (
        (capped, escape(capped["level"]) + " cap per session"),
        (uncapped, "No time cap"),
    ):
        items.append(f"""
        <tr><th scope="row">{label}</th>
        <td>{estimate(row, "residual_auroc", ".3f")}</td>
        <td>{estimate(row, "cost", ".2f").replace("</b>", "×</b>")}</td></tr>""")
    return f"""
    <table><caption>{support(capped)}</caption>
      <thead><tr><th>Added delay</th><th>AUROC</th><th>Time cost</th></tr></thead>
      <tbody>{"".join(items)}</tbody>
    </table>"""


def phases(data, transfer):
    matrix = data["fresh"]["intensity"]["confusion_counts"]
    provider = next(c for c in data["robustness"]["cells"] if c["scenario"] == "S2/1ms")
    stress = data["stress"]
    worst = next(
        c
        for c in stress["cells"]
        if c["sensor"] == "S1" and c["scenario"] == stress["worst"]["S1"]["auroc"]
    )
    topics = (
        (
            "Available signals",
            "Proxy tested",
            "The time between assistant events was a weak substitute for provider logs. "
            f"AUROC was {estimate(provider, 'gap_auroc', '.3f')} "
            f"({support(provider)}). We lack request start and end times. "
            f"On a disjoint sample of {transfer['sessions']:,} AgentLogs pull requests, raw commit gaps ranked public discussion with AUROC {estimate(transfer, 'gap_auroc', '.3f')} "
            f"({transfer['positives']:,} positives among {transfer['gaps']:,} gaps). This separate endpoint measures comments and reviews. It cannot establish control.",
        ),
        (
            "Message delivery",
            "Measured",
            "We measured elapsed time from the previous tool call or result to the next call. "
            "We subtracted the expected writing time for that tool input length, using a fit frozen on development data.",
        ),
        (
            "Session supervision",
            "Limited",
            f"The detector classified {matrix[1][2]} of {sum(matrix[1])} sessions with loosely spaced deliveries as closely supervised. "
            "Timing does not reliably separate loose from close supervision.",
        ),
        (
            "Changes over time",
            "Simulated",
            "At the primary threshold the detector missed every simulated switch in delivery rate. Performance on real transfers of control remains unmeasured.",
        ),
        (
            "Stress tests",
            "Simulated",
            f"The lowest full-log AUROC on fully synthetic traces was {estimate(worst, 'residual_auroc', '.3f')} "
            f"({support(worst)}). The explorer shows the joint conditions behind this result. "
            "Simulations test sensitivity to assumptions and cannot establish field performance.",
        ),
        (
            "Intent and control",
            "Future work",
            "A sealed routing simulation pairs identical visible actions with different causes. Testing benign and malicious intent in people requires independently labelled cases.",
        ),
        (
            "Incident review",
            "Offline tool",
            "The local reviewer flags calls for follow-up. Check delivery and queue logs, tool latency and authorized access records before drawing conclusions.",
        ),
    )
    return "".join(
        f"<details><summary>{title}<span>{status}</span></summary><p>{copy}</p></details>"
        for title, status, copy in topics
    )


def render(data):
    """Build one offline HTML artifact from signed-off, aggregate-only inputs."""
    from base64 import b64encode
    from hashlib import sha256
    import demo

    validate(data)
    folder = ROOT / "site"

    def asset(name):
        return (folder / name).read_text(encoding="utf8")

    def encode(b):
        return b64encode(b).decode("ascii")

    css = asset("shell.css") + "\n" + asset("demo.css")
    for path in sorted((folder / "type").glob("*/*.woff2")):
        css = css.replace(
            path.relative_to(folder).as_posix(),
            "data:font/woff2;base64," + encode(path.read_bytes()),
        )
    for name in ("dusk", "portrait", "fork", "night"):
        css = css.replace(
            name + ".webp",
            "data:image/webp;base64,"
            + encode((folder / (name + ".webp")).read_bytes()),
        )
    code = [
        asset(file + ".js")
        for file in ("scene", "flight", "garden", "weather", "demo", "shell", "story")
    ]
    policy = " ".join(
        "'sha256-" + encode(sha256(js.encode()).digest()) + "'" for js in code
    )
    scripts = "\n".join("<script>" + js + "</script>" for js in code)
    fresh = data["fresh"]
    primary = fresh["primary"]
    draws = primary["ci95"]["delta_precision_90"]["valid"]
    extra = json.loads((ROOT / "extension.json").read_text(encoding="utf8"))
    transfer = extra["external_followup"]["measurement"]
    arrow = '<svg viewBox="0 0 20 20" class="arrow" aria-hidden="true"><path d="M4 16 16 4 M5 4h11v11" stroke="currentColor" fill="none" stroke-width="1.75"/></svg>'
    emblem = '<svg aria-hidden="true" viewBox="0 0 32 30" fill="currentColor"><path id="wing" d="M0 2h6v3h4v3h3v4h2v6h-3v3h2v5h-4v2H4v-3H2v-5h3v-3H2v-5H0z"/><use href="#wing" transform="translate(32 0) scale(-1 1)"/><path d="M14 4h1v4h-1zm3 0h1v4h-1z"/></svg>'
    pulse = "".join(
        f'<i style="--n:{x}px;--shift:-{i * 0.3}s" aria-hidden="true"></i>'
        for i, x in enumerate((7, 16, 22, 13, 8))
    )
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0c0c10">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; worker-src blob:; font-src data:; img-src data:; style-src 'unsafe-inline'; script-src {policy}; base-uri 'none'; form-action 'none'">
<meta name="description" content="Explore a sealed agent simulation. Compare two traces, inspect the pauses and test how far timing can take you in finding outside instructions.">
<meta name="canary" content="{escape(data["canary"])}">
<title>Interleave — A Pause Is Not a Person</title>
<style>{css}</style>
<noscript><style>#motion,#sound,#flight,#garden,.paths{{display:none}}.stage{{opacity:.8}}.world{{opacity:.32}}</style></noscript>
</head><body>
<a class="skip" href="#main">Skip to research</a>
<div class="world" aria-hidden="true">
 <div class="horizon dusk"></div>
 <div class="horizon forest"></div>
 <div class="horizon lake"></div>
 <div class="twilight"></div>
 <div class="shine"></div>
 <canvas id="weather"></canvas>
</div>
<div id="top">
<header class="wrap mast">
 <a class="brand" href="#top" aria-label="Interleave home">{emblem} Interleave</a>
 <div class="tools">
  <button id="sound" type="button" aria-pressed="false" hidden><span class="notes" aria-hidden="true">{pulse}</span><span>Sound off</span></button>
  <button id="motion" type="button" aria-label="Ambient animation" aria-pressed="true" hidden><i></i></button>
  <button type="button" id="open-chapters" aria-haspopup="dialog">Index <span aria-hidden="true">✧</span></button>
 </div>
</header>
</div>
<dialog id="chapters" aria-label="Story index">
 <button id="close-chapters" aria-label="Close index">Close &nbsp; ×</button>
 <nav aria-label="Story chapters">
  <a href="#top"><small>Prologue</small> The garden</a>
  <a href="#trail"><small>I</small> Two paths</a>
  <a href="#lab"><small>II</small> The experiment</a>
  <a href="#findings"><small>III</small> The evidence</a>
  <a href="#method"><small>IV</small> The method</a>
  <a href="#limits"><small>V</small> After the pause</a>
  <a href="../paper/report.pdf"><small>PDF</small> Read the paper {arrow}</a>
 </nav>
</dialog>
<main id="main">
<div class="arrival">
 <section class="wrap hero">
  <div class="hero-copy">
   <p class="eyebrow"><span class="pin" aria-hidden="true">✶</span> An agent attribution study</p>
   <h1>A pause is<br><em>not a person.</em></h1>
   <p class="lead">When an AI agent falls silent, is someone<br class="wide"> on the other side?</p>
   <div class="actions">
    <a class="story-link" href="#trail"><span class="seal">{arrow}</span>Follow the story</a>
    <a class="textlink" href="#lab">Try the experiment {arrow}</a>
   </div>
  </div>
  <figure class="stage" aria-labelledby="diagram-title diagram-description">
   <canvas id="flight" aria-hidden="true"></canvas>
   <noscript><div class="still-art" aria-hidden="true">{emblem.replace('id="wing"', 'id="stillwing"').replace("#wing", "#stillwing")}</div></noscript>
   <figcaption class="visually-hidden"><span id="diagram-title">Butterfly drawn from text characters.</span>
    <span id="diagram-description">Decorative artwork. Use the animation control to pause. The measured traces are in the experiment below.</span></figcaption>
  </figure>
 </section>
 <div class="wrap credits"><span>Apart Research</span><a href="../paper/report.pdf">Read the paper {arrow}</a></div>
</div>
 <section class="trail" id="trail">
  <div class="scene-copy">
   <p class="eyebrow">I &nbsp; / &nbsp; At the fork</p>
   <h2>Two paths.<br><em>The same footprints.</em></h2>
   <p>One agent chooses a shortcut.<br>Another follows a hidden instruction.</p>
   <a class="trail-link" href="#lab">Compare their traces {arrow}</a>
  </div>
  <div class="paths" aria-hidden="true"><span class="moth west"><i></i><i></i></span><span class="moth east"><i></i><i></i></span></div>
 </section>
 <section class="wrap block" id="lab" aria-labelledby="demo-title">
  <div class="chapter">
   <div><p class="eyebrow">II &nbsp;/&nbsp; Sealed simulation</p>
   <h2 id="demo-title">Who changed<br>the <em>route?</em></h2></div>
   <p class="copy">Two agents took a reserved lane. One chose the cheapest route. The other followed a priority instruction planted in a job card. Can you tell which is which?</p>
  </div>
  {demo.render()}
 </section>
 <section id="pond" class="pond">
  <div class="scene-copy">
   <p class="eyebrow">A different question</p>
   <h2>A trace can show<br><em>when.</em> Can it<br>show <em>who?</em></h2>
   <p>In {primary["sessions"]:,} real sessions we looked for something narrower. Did a message arrive before the next tool call?</p>
   <a class="trail-link" href="#findings">See the evidence {arrow}</a>
  </div>
  <div class="ripples" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
 </section>
 <div class="paper">
 <section class="wrap block" id="findings">
  <div class="chapter">
   <div><p class="eyebrow">III &nbsp;/&nbsp; Held-out results · SWE-chat</p>
   <h2>What a pause<br>can <em>tell us.</em></h2></div>
   <p class="copy">Longer tool inputs take time to write. Subtracting that expected writing time helped us find logged messages. Compare the original rule with one that filters more automated notifications.</p>
  </div>
  <fieldset>
   <legend>Compare delivery rules</legend>
   <input type="radio" name="rule" id="original" checked><label for="original">Original labels</label>
   <input type="radio" name="rule" id="stricter"><label for="stricter">Stricter labels</label>
   {finding(primary, "primary")}
   {finding(fresh["refined"], "refined")}
  </fieldset>
  <p class="note">Brackets show 95% intervals from {draws:,} whole-session bootstrap draws. Both scores use the same calls. AUROC measures how often a delivery ranks above a non-delivery, giving ties half credit.</p>
  <div class="cost two">
   <div><p class="eyebrow">Simulated delays on observed gaps</p>
    <h2>Waiting has<br>a <em>cost.</em></h2>
    <p class="copy">We added delays to calls without a delivery. Removing the time cap weakened detection, but increased waiting time.</p>
   </div>
   <div>{tradeoff(data["robustness"]["cells"])}
    <p class="note">Time cost compares total gap time after and before padding on calls without deliveries. Both settings use the same length-aware policy. Brackets show 95% intervals.</p>
    <a class="textlink" href="../explorer.html">Explore the failure map {arrow}</a></div>
  </div>
 </section>
 </div>
 <section class="wrap block two" id="method">
  <div><p class="eyebrow">IV &nbsp;/&nbsp; Method</p><h2>From a gap<br>to a <em>flag.</em></h2>
  <p class="copy">Open each stage to see what we measured and where the evidence runs out.</p>
  <a class="textlink" href="../paper/card.pdf">Get the field card {arrow}</a></div>
  <div>{phases(data, transfer)}</div>
 </section>
 <section class="wrap block" id="limits">
   <p class="eyebrow">V &nbsp;/&nbsp; After the pause</p>
   <h2>Who sent the <em>message?</em></h2>
   <p class="copy">An automated notification can look like an instruction. Someone can also watch silently or approve many actions in advance. Use a timing flag to look for independent evidence before drawing a conclusion about a person.</p>
   <a href="../paper/report.pdf" class="story-link"><span class="seal">{arrow}</span>Read the paper</a>
 </section>
 <canvas id="garden" aria-hidden="true"></canvas>
</main>
<footer class="wrap foot">
 <div><h3>Interleave</h3><p>Anand B and Krishang Zinzuwadia<br>Apart Research · Agent Attribution</p></div>
 <div><h3>Data credits</h3><p>SALT-NLP · SWE-chat (ODC-By)<br>Trace Commons · Agent Traces and RisenLab · AgentLogs (CC BY 4.0)</p></div>
 <a class="textlink" href="#top">Back to top ↑</a>
</footer>
{scripts}
</body></html>
"""


if __name__ == "__main__":
    evidence = json.loads((ROOT / "evidence.json").read_text(encoding="utf8"))
    page = render(evidence)
    (ROOT / "site" / "index.html").write_text(page, encoding="utf8", newline="\n")
