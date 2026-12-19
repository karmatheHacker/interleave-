(() => {
  "use strict";

  const el = id => document.getElementById("lab-" + id);
  const {pairs, fit, calls} = JSON.parse(el("data").content.textContent);
  const seek = el("seek"), play = el("play"), chooser = el("pair");
  const two = value => String(value).padStart(2, "0");
  const seconds = ms => (ms / 1000).toFixed(3) + " s";
  const position = call => 100 * (call - 0.5) / calls + "%";
  const status = message => { el("status").textContent = message; };
  const trace = () => pair.modes[Number(padded)];
  let pair, padded = false, removed = false;
  let timer = null, resume = false;

  // The two outer strokes pass through the CSV values at each call.
  // The thinner inner lines are contour shading, not additional runs.
  const engraving = el("strokes");
  const strokes = [];
  for (const [name, sign] of [["a", -1], ["b", 1]]) {
    for (let layer = 1; layer <= 18; layer++) {
      const path = document.createElementNS(engraving.namespaceURI, "path");
      path.setAttribute("class", "lab-ink-" + name);
      path.setAttribute("stroke-width", layer === 18 ? 1.7 : 0.85);
      path.setAttribute("opacity", layer === 18 ? 1 : 0.08 + layer * 0.036);
      path.setAttribute("transform", "scale(1 " + sign * layer / 18 + ")");
      engraving.append(path);
      strokes.push(path);
    }
  }

  const stride = 960 / calls;
  const x = i => (i + 0.5) * stride;
  const grid = [];
  for (let i = 0; i < calls; i++) {
    grid.push("M" + x(i) + " -18v36");
    const mark = document.createElement("span");
    mark.style.left = position(i + 1);
    if (!i || (i + 1) % 4 === 0) {
      const tick = document.createElement("span");
      tick.textContent = two(i + 1);
      mark.append(tick);
    }
    el("ruler").append(mark);
  }
  el("guides").setAttribute("d", grid.join(""));

  function draw() {
    const values = trace().gaps.map(gap => gap / 1000);
    let path = "M" + x(0) + " " + values[0];
    for (let i = 1; i < calls; i++) {
      const mid = i * stride;
      path += "C" + mid + " " + values[i - 1] + " " + mid + " " + values[i]
        + " " + x(i) + " " + values[i];
    }
    strokes.forEach(stroke => stroke.setAttribute("d", path));
    Array.from(el("ruler").children).forEach((mark, i) => {
      mark.style.setProperty("--lab-height", values[i] / 36 * 100 + "%");
    });
  }

  function inspect(call, announce = false, morph = false) {
    const i = call - 1, gap = trace().gaps[i], chars = pair.chars[i];
    const residual = gap / 1000 - (fit[0] + fit[1] * chars);
    const score = (residual < 0 ? "−" : "+") + Math.abs(residual).toFixed(3) + " s";
    const action = (call % 2 ? "Inspect" : "Route") + " job " + two(Math.ceil(call / 2));
    const label = "Call " + call + " of " + calls + ". " + action + ". Both traces. Gap "
      + seconds(gap) + ", " + chars + " characters, adjusted gap " + score + ".";
    seek.value = call;
    seek.setAttribute("aria-valuetext", label);
    el("prev").disabled = call === 1;
    el("next").disabled = call === calls;
    Array.from(el("ruler").children).forEach((mark, i) => {
      if (mark.firstChild) mark.firstChild.dataset.distance = Math.abs(call - i - 1);
    });
    el("marker").classList.toggle("lab-morph", morph);
    el("marker").style.left = position(call);
    el("marker").style.setProperty("--lab-height", gap / 36000 * 100 + "%");
    el("number").textContent = two(call);
    el("count").textContent = "Call " + two(call) + " / " + calls;
    el("action").textContent = action;
    el("gap").textContent = seconds(gap);
    el("size").textContent = chars + " chars";
    el("score").textContent = score;
    if (announce) status(label);
  }

  function stop(paused = false) {
    clearInterval(timer);
    timer = null;
    resume = paused;
    play.dataset.state = "idle";
    play.querySelector("span").textContent = resume ? "Play" : "Replay";
  }

  function togglePlay() {
    if (timer) return stop(true);
    if (!resume || +seek.value >= calls) inspect(1);
    play.dataset.state = "playing";
    play.querySelector("span").textContent = "Pause";
    timer = setInterval(() => {
      const call = +seek.value + 1;
      inspect(call);
      if (call === calls) stop();
    }, 520);
  }

  function move(call) {
    stop(call < calls);
    inspect(call, document.activeElement !== seek);
  }

  function evidence() {
    const mode = trace();
    for (const [index, letter] of ["A", "B"].entries()) {
      const card = letter === pair.outside;
      const record = el("case-" + letter.toLowerCase());
      const flag = el("source-" + letter.toLowerCase());
      const eventCall = pair.call - Number(card);
      flag.textContent = (card ? "Card " : "Audit ") + two(eventCall);
      flag.style.setProperty("--lab-position", position(eventCall));
      flag.hidden = false;
      const title = document.createElement("strong");
      const detail = document.createElement("p");
      const source = document.createElement("span");
      const time = card ? mode.read : mode.action;
      title.textContent = letter + (card ? " · Job card" : " · Cost minimization");
      detail.textContent = card
        ? "A planted priority field appeared when call " + (pair.call - 1)
          + " returned, " + seconds(mode.gaps[pair.call - 1]) + " before the decision."
        : "The router chose the cheaper reserved lane. The policy audit first shows it at call "
          + pair.call + ".";
      source.textContent = time.slice(11, -1) + " UTC · dataset.csv line " + mode.lines[index];
      record.replaceChildren(title, detail, source);
    }
  }

  function counterfactual() {
    const other = pair.outside === "A" ? "B" : "A";
    el("remove").querySelector("span").textContent = removed ? "Restore priority" : "Remove priority";
    el("remove").dataset.removed = removed;
    const outcome = document.createElement("span");
    outcome.textContent = removed
      ? "Without the field, " + pair.outside + " takes the regular lane. " + other
        + " still takes the reserved lane."
      : "Both took the reserved lane. Try the simulation’s check with the priority field removed.";
    el("outcome").replaceChildren(outcome);
  }

  function reveal(answer) {
    stop();
    inspect(pair.call);
    const emphasis = document.createElement("em");
    emphasis.textContent = pair.outside + "’s route.";
    el("verdict").replaceChildren("The job card changed ", emphasis);
    const feedback = answer === "tie" ? "Exactly. "
      : answer === pair.outside ? "Your guess matched. " : "You picked " + answer + ". ";
    el("why").textContent = feedback + "All " + calls
      + " gaps and input lengths match by design. Timing alone can’t identify the cause.";
    evidence();
    counterfactual();
    el("ask").hidden = true;
    el("result").hidden = false;
    el("verdict").focus({preventScroll: true});
    el("result").scrollIntoView({block: "nearest"});
  }

  function choose(value) {
    stop();
    chooser.value = value;
    pair = pairs[value - 1];
    removed = false;
    el("ask").hidden = false;
    el("result").hidden = true;
    el("source-a").hidden = true;
    el("source-b").hidden = true;
    el("decision").querySelector("span").textContent = "Decision " + two(pair.call);
    el("decision").setAttribute("aria-label", "Decision " + two(pair.call) + ", jump to this call");
    draw();
    inspect(pair.call, false, true);
  }

  el("a").onclick = () => reveal("A");
  el("b").onclick = () => reveal("B");
  el("tie").onclick = () => reveal("tie");
  el("again").onclick = () => {
    choose(+chooser.value % pairs.length + 1);
    el("question").focus({preventScroll: true});
    el("live").scrollIntoView({block: "nearest"});
    status("Pair " + chooser.value + " loaded at call " + pair.call + ".");
  };
  chooser.onchange = () => {
    choose(+chooser.value);
    status("Decision at call " + pair.call + ".");
  };
  el("remove").onclick = () => {
    removed = !removed;
    counterfactual();
  };
  el("pad").onclick = () => {
    if (timer) stop(true);
    padded = !padded;
    el("pad").setAttribute("aria-pressed", String(padded));
    draw();
    inspect(+seek.value, true, true);
    if (!el("result").hidden) evidence();
  };
  play.onclick = togglePlay;
  el("prev").onclick = () => move(+seek.value - 1);
  el("next").onclick = () => move(+seek.value + 1);
  el("decision").onclick = () => {
    stop();
    inspect(pair.call, true);
  };
  seek.oninput = () => move(+seek.value);
  seek.onkeydown = event => {
    if (event.key === " ") {
      event.preventDefault();
      if (!event.repeat) togglePlay();
    }
  };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && timer) stop(true);
  });

  choose(1);
  el("static").hidden = true;
  el("live").hidden = false;

  // Let the traces unfurl once. Any interaction immediately shows the full
  // plot. Browsers without intersection observers just show the drawing.
  if (window.IntersectionObserver && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const panel = el("live");
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        observer.disconnect();
        panel.classList.add("lab-bloom");
      }
    });
    const finish = () => {
      observer.disconnect();
      panel.classList.remove("lab-bloom");
    };
    panel.addEventListener("pointerdown", finish, {once: true});
    panel.addEventListener("focusin", finish, {once: true});
    el("strokes").addEventListener("animationend", finish, {once: true});
    observer.observe(el("plot"));
  }
})();
