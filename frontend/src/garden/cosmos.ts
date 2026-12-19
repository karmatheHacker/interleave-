/*
 * ASCII cosmos garden for the hero.
 *
 * Ported from Anand's `site/garden.js` (petal surfaces projected onto a type grid,
 * phyllotactic florets, punctuation stems and fronds). Changes for the hero:
 *  - palettes retuned to the bougainvillea photo (wine, blush, ivory, sage),
 *  - plants frame the headline from the lower edge and the sides instead of
 *    filling the middle of the frame,
 *  - a staggered bloom-in on load, pointer breeze, and a still frame for
 *    reduced motion.
 */

type Palette = readonly string[];

// Retuned to the hero photo: wine shadows, blush petals, ivory highlights.
const BLUSH: Palette = ['#5a2a35', '#743645', '#934a58', '#b0646f', '#c98a8a', '#dcaba2', '#ecccbe', '#fbeee4'];
const IVORY: Palette = ['#5e4c4a', '#7a6662', '#9a857d', '#b9a496', '#d4c0ad', '#e8d6c2', '#f5e9da', '#fffaf2'];
const ROSE: Palette = ['#4c1626', '#6a1d33', '#8c2643', '#ad3457', '#c9506f', '#de7a90', '#eea7b4', '#fbdbe0'];
const POLLEN: Palette = ['#b7562f', '#de7a3c', '#f0974e', '#f7c27f', '#fff0c9'];
const LEAF: Palette = ['#2b3229', '#3d4639', '#55604d', '#717c66', '#98a08a'];

const LETTERS = ['.:,', '~:!', 'i;=', '+x/', 'vta', 'xXo', 'a%#', '&@M'];

/** [x, flower y, radius (of height), front-facing, roll, palette, stem lean, opacity] */
type Specimen = [number, number, number, number, number, Palette, number, number];

const WIDE: Specimen[] = [
  // back row, dimmer, peeking in at the sides
  [0.03, 0.34, 0.11, 0.45, -0.6, IVORY, 0.12, 0.5],
  [0.972, 0.3, 0.13, 0.48, 0.55, BLUSH, -0.14, 0.5],
  [0.25, 0.86, 0.11, 0.40, 0.25, IVORY, -0.04, 0.55],
  [0.76, 0.87, 0.115, 0.36, -0.3, BLUSH, 0.05, 0.55],
  [0.5, 0.93, 0.1, 0.42, 0.1, IVORY, 0.0, 0.5],
  // front row
  [0.07, 0.74, 0.2, 0.80, -0.34, BLUSH, 0.11, 1],
  [0.935, 0.71, 0.215, 0.74, 0.44, ROSE, -0.17, 1],
  [0.19, 0.97, 0.17, 0.60, -0.44, IVORY, 0.17, 1],
  [0.36, 0.95, 0.16, 0.58, 0.35, ROSE, -0.05, 1],
  [0.63, 0.96, 0.17, 0.60, -0.2, BLUSH, 0.07, 1],
  [0.83, 0.98, 0.18, 0.63, 0.25, IVORY, -0.07, 1],
];

const NARROW: Specimen[] = [
  [0.02, 0.18, 0.11, 0.45, -0.4, IVORY, 0.08, 0.55],
  [0.98, 0.14, 0.12, 0.5, 0.36, BLUSH, -0.12, 0.55],
  [0.12, 0.86, 0.17, 0.55, -0.35, ROSE, 0.1, 1],
  [0.88, 0.84, 0.19, 0.7, 0.4, BLUSH, -0.12, 1],
  [0.5, 0.96, 0.15, 0.6, 0.15, IVORY, 0.03, 1],
];

const WIDE_GRASS: [number, number, number][] = [
  [0.06, 0.52, 0.09], [0.2, 0.7, -0.1], [0.31, 0.78, 0.08], [0.45, 0.84, -0.06],
  [0.57, 0.83, 0.07], [0.69, 0.76, -0.09], [0.8, 0.66, 0.1], [0.95, 0.48, -0.12],
];
const NARROW_GRASS: [number, number, number][] = [[0.08, 0.7, 0.1], [0.35, 0.84, -0.12], [0.68, 0.82, 0.12], [0.93, 0.66, -0.1]];

type Plant = {
  x: number; y: number; h: number; opacity: number; phase: number; delay: number;
  stalk: HTMLCanvasElement; flower: HTMLCanvasElement | null;
};

export function createCosmos(canvas: HTMLCanvasElement, opts: { reducedMotion: boolean }): () => void {
  const scene = canvas.getContext('2d');
  if (!scene) return () => {};
  const { cos, sin, PI, min, max, round, hypot } = Math;

  let seed = 1;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const pick = <T,>(list: readonly T[] | string): T => list[Math.floor(random() * list.length)] as T;

  let width = 0, height = 0, dpr = 1, scale = 1;

  function layer(w: number, h: number) {
    const c = document.createElement('canvas');
    c.width = Math.ceil(w * dpr);
    c.height = Math.ceil(h * dpr);
    const g = c.getContext('2d')!;
    g.scale(dpr, dpr);
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    return g;
  }
  const type = (g: CanvasRenderingContext2D, size: number, bold = true) => {
    g.font = `${bold ? 'bold ' : ''}${size}px "SF Mono", ui-monospace, Menlo, "Courier New", monospace`;
  };
  const glyph = (g: CanvasRenderingContext2D, ch: string, x: number, y: number, color: string) => {
    g.fillStyle = color;
    g.fillText(ch, x, y);
  };
  function halo(g: CanvasRenderingContext2D, r: number, color: string) {
    const light = g.createRadialGradient(0, 0, 0, 0, 0, r);
    light.addColorStop(0, color);
    light.addColorStop(1, color.slice(0, 7) + '00');
    g.fillStyle = light;
    g.fillRect(-r, -r, r * 2, r * 2);
  }

  function blossom(r: number, view: number, angle: number, colors: Palette, petals: number, cup: number) {
    const half = Math.ceil(1.22 * r + 4);
    const g = layer(half * 2, half * 2);
    g.translate(half, half);
    const font = max(5.5, min(9.6, r * 0.055));
    const dx = font * 0.6, dy = font * 0.86;
    const pitch = Math.sqrt(1 - view * view);
    const step = (2 * PI) / petals;
    const grid = new Map<number, { col: number; row: number; light: number; depth: number; t: number; edge: boolean }>();
    const phase = random() * step;
    for (let k = 0; k < petals; k++) {
      const a = k * step + phase + (random() - 0.5) * 0.15;
      const reach = 0.9 + random() * 0.15;
      const breadth = (1.52 + 0.31 * random()) / petals;
      const fold = cup + 0.14 * (random() - 0.5);
      const turn = random() * 0.32 - 0.16;
      const shade = random() * 0.2 - 0.1;
      const n = Math.ceil((r / dx) * 2.5);
      for (let i = 0; i <= n; i++) {
        const t = i / n;
        const wide = breadth * Math.pow(sin(PI * (0.96 * t ** 1.54 + 0.03)), 0.58);
        const count = Math.ceil(wide * n);
        for (let j = -count; j <= count; j++) {
          const v = j / count;
          const scallop = 0.021 * cos(3 * PI * v) + 0.084 * v * v;
          const u = 0.09 + t * (reach - 0.09 - scallop);
          const w = wide * v + turn * t * (1 - t);
          const x = u * cos(a) - w * sin(a);
          const y = u * sin(a) + w * cos(a);
          const z = t * (fold + 0.055 * v * v + turn * v + 0.028 * cos(3 * PI * v)) + 0.045 * sin(t * PI * 1.6);
          const h = y * view - z * pitch;
          const depth = y * pitch + z * view;
          const col = round(((x * cos(angle) - h * sin(angle)) * r) / dx);
          const row = round(((x * sin(angle) + h * cos(angle)) * r) / dy);
          const key = col + row * 4096;
          const front = grid.get(key);
          if (front && depth <= front.depth) continue;
          const ridge = cos(11 * v + 0.6 * sin(t * 4));
          const light = 0.2 + 0.58 * t + 0.17 * ridge + 0.13 * sin(v * 25) + shade - 0.095 * x - 0.08 * y + 0.06 * v * v;
          grid.set(key, { col, row, light, depth, t, edge: i === n || Math.abs(v) === 1 });
        }
      }
    }
    // Dark backing so the glyphs read cleanly over the photo.
    g.fillStyle = 'rgba(14, 9, 11, 0.86)';
    for (const { col, row } of grid.values()) g.fillRect((col - 0.5) * dx, (row - 0.5) * dy, dx + 0.9, dy + 0.9);
    halo(g, half, colors[3] + '22');
    type(g, font);
    for (const { col, row, light, t, edge } of grid.values()) {
      if (edge && random() < 0.16) continue;
      const density = min(7, max(0, round(7 * light + random() * 1.7 - 0.85)));
      const ink = colors[min(7, density + (t < 0.5 ? 1 : 0))];
      glyph(g, pick<string>(LETTERS[density]), col * dx, row * dy, ink);
    }
    g.rotate(angle);
    const core = 0.174 * r, oval = 0.52 + view * 0.48;
    g.translate(0, -core * pitch * 0.48);
    halo(g, core * 1.8, '#ff8a4a33');
    g.fillStyle = '#4a1d16';
    g.beginPath();
    g.ellipse(0, 0, core, core * oval, 0, 0, 2 * PI);
    g.fill();
    const dots = max(12, round((core * core) / (font * 0.32) ** 2));
    type(g, font);
    for (let i = 0; i < dots; i++) {
      const a = i * 2.399963, t = Math.sqrt(i / dots);
      const tone = min(4, Math.floor(t * 3.1 + random() * 1.3));
      glyph(g, pick<string>('o*+%#'), core * t * cos(a), core * t * sin(a) * oval, POLLEN[tone]);
    }
    for (let i = 0; i < core * 1.3; i++) {
      const a = i * 2.399963, d = core * (1.04 + random() * 0.33);
      glyph(g, pick<string>('.!+*'), cos(a) * d, sin(a) * d * oval - 2, pick(POLLEN.slice(2)));
    }
    return g.canvas;
  }

  function stroke(g: CanvasRenderingContext2D, x: number, y: number, vx: number, vy: number, bow: number, ink: string, grass = false) {
    const length = hypot(vx, vy) || 1;
    const n = Math.ceil(length / (grass ? 4 : 4.5));
    for (let i = 0; i <= n; i++) {
      const t = i / n, bend = bow * t * (1 - t);
      const ddx = vx - (vy / length) * bow * (1 - 2 * t);
      const ddy = vy + (vx / length) * bow * (1 - 2 * t);
      const ch = Math.abs(ddx) < 0.26 * Math.abs(ddy) ? '|' : Math.abs(ddy) < 0.35 * Math.abs(ddx) ? '-' : ddx * ddy < 0 ? '/' : '\\';
      glyph(g, grass && i === n ? "'" : ch, x + vx * t - (vy / length) * bend, y + vy * t + (vx / length) * bend, ink);
    }
  }
  function frond(g: CanvasRenderingContext2D, x: number, y: number, dir: number, size: number, pale: boolean) {
    const vx = dir * size, vy = -size * (0.55 + random() * 0.54);
    const bow = -size * dir * 0.67;
    const length = hypot(vx, vy);
    type(g, max(6, 8 * scale));
    stroke(g, x, y, vx, vy, bow, pale ? LEAF[3] : LEAF[1], true);
    for (let k = 0; k < 16; k++) {
      const t = 0.08 + k * 0.055, sign = k % 2 ? -1 : 1;
      const arc = (bow * t * (1 - t)) / length;
      const u = x + vx * t - vy * arc, v = y + vy * t + vx * arc;
      const a = Math.atan2(vy, vx) + sign * (0.44 + 0.6 * (1 - t));
      const reach = (0.27 + 0.25 * random()) * size * (1 - 0.72 * t);
      stroke(g, u, v, cos(a) * reach, sin(a) * reach, -dir * reach * 0.45, LEAF[round(random() * 2) + (pale ? 1 : 0)], true);
    }
  }
  function spray(g: CanvasRenderingContext2D, at: number, top: number, drift: number) {
    const x = at * width, y = top * height;
    const len = height - y;
    const bend = drift * height;
    const along = (t: number) => x + bend * (1 - (1 - t) ** 2);
    type(g, max(6, 9 * scale));
    for (let i = 0; i < len; i += 4) {
      const t = i / len;
      const slant = ((1 - t) * 2 * bend) / len;
      glyph(g, Math.abs(slant) < 0.32 ? '|' : slant < 0 ? '/' : '\\', along(t), y + i, LEAF[2]);
    }
    for (let j = 0; j < 15; j++) {
      const t = (j / 15) ** 1.4 * 0.48;
      const side = j % 2 ? 1 : -1;
      const vx = side * (t + 0.05) * len * 0.29 - 0.035 * bend;
      const vy = -(0.02 + t * 0.15 + 0.04 * random()) * len;
      const a = along(t), b = y + t * len;
      stroke(g, a, b, vx, vy, -side * len * 0.042, LEAF[1], true);
      glyph(g, pick<string>('i!~'), a + vx, b + vy, LEAF[4]);
      glyph(g, pick<string>('*o+'), a + vx + side * 2, b + vy - 4, pick([IVORY[5], BLUSH[5], ROSE[5]]));
    }
  }
  function stem(h: number, lean: number, curve: number, pale: boolean, isBud: boolean) {
    const margin = Math.ceil(max(24, h * 0.45) + Math.abs(lean) + Math.abs(curve));
    const g = layer(margin * 2, h + 24);
    g.translate(margin, 18);
    const x = (t: number) => t * lean + curve * sin(PI * t);
    for (let k = 0; k < 4; k++) {
      const t = 0.26 + k * 0.18 + random() * 0.1;
      frond(g, x(t), t * h, k % 2 ? -1 : 1, (0.14 + 0.13 * random()) * h, pale && k < 2);
    }
    type(g, max(7.5, scale * 10));
    for (let y = 0; y < h; y += 4.4) {
      const t = y / h, u = x(t);
      const slope = ((x(t + 0.01) - u) / h) * 100;
      glyph(g, Math.abs(slope) < 0.35 ? pick<string>('!|i') : slope < 0 ? '/' : '\\', u, y, LEAF[pale ? 4 : 2]);
      if (pale) glyph(g, pick<string>('|i:.'), u - 2, y + 1, LEAF[1]);
    }
    if (isBud) {
      g.rotate(-lean / h - (curve * 2) / h);
      type(g, max(6, 8 * scale));
      for (let yy = 0; yy < 4; yy++)
        for (let xx = -1; xx <= 1; xx++)
          glyph(g, pick<string>('o*i/#'), xx * (yy === 3 ? 2 : 4), -4 * yy, yy > 1 ? BLUSH[5] : LEAF[3]);
    }
    return g.canvas;
  }

  let plants: Plant[] = [];
  let dust: { x: number; y: number; phase: number; ink: string; char: string }[] = [];
  let background: HTMLCanvasElement | null = null;

  function arrange() {
    seed = 2386;
    for (const p of plants) { p.stalk.width = 0; if (p.flower) p.flower.width = 0; }
    plants = [];
    const narrow = width / height < 1.1;
    const specimens = narrow ? NARROW : WIDE;
    const back = layer(width, height);
    // A thin understory of budding sprigs along the lower edge.
    for (let i = 0; i < (narrow ? 9 : 18); i++) {
      const x = random() * width, y = (0.62 + random() * 0.3) * height;
      const h = height - y + 10;
      const sprig = stem(h, 0.3 * (random() - 0.5) * height, (random() - 0.5) * h * 0.34, false, true);
      back.globalAlpha = 0.2 + random() * 0.3;
      back.drawImage(sprig, x - (0.5 * sprig.width) / dpr, y - 18, sprig.width / dpr, sprig.height / dpr);
      sprig.width = 0;
    }
    back.globalAlpha = 0.7;
    for (const [a, t, d] of narrow ? NARROW_GRASS : WIDE_GRASS) spray(back, a, t, d);
    background = back.canvas;

    const sizeBoost = min(1.15, max(0.85, width / height / 1.8));
    specimens.forEach(([x, y, radius, view, roll, colors, lean, opacity]) => {
      const h = height * (1 - y) + 10;
      const r = narrow ? min(height * radius * 0.62, width * radius * 1.45) : height * radius * sizeBoost;
      const stalk = stem(h, lean * height, (random() - 0.5) * h * 0.34, opacity > 0.65, false);
      const flower = blossom(r, view, roll, colors, pick([8, 8, 9]), view < 0.5 ? 0.24 : 0.14);
      // Bloom outward from the centre line.
      const delay = 0.15 + Math.abs(x - 0.5) * 0.9 + (1 - opacity) * 0.25;
      plants.push({ x: x * width, y: y * height, h, stalk, flower, opacity, phase: random() * 2 * PI, delay });
    });
    // Back row draws first.
    plants.sort((a, b) => a.opacity - b.opacity);
    dust = Array.from({ length: round(width / 16) }, () => ({
      x: random() * width, y: random() * height, phase: random() * 2 * PI,
      ink: pick([IVORY[7], POLLEN[3], BLUSH[6]]), char: pick<string>('.....+:*'),
    }));
  }

  let time = 0, intro = opts.reducedMotion ? 10 : 0;
  let cursorX = -10000, cursorY = 0, breeze = 0;
  const ease = (t: number) => 1 - (1 - min(1, max(0, t))) ** 3;

  function draw() {
    scene!.clearRect(0, 0, width, height);
    const groundIn = ease(intro / 1.2);
    if (background) {
      scene!.globalAlpha = groundIn;
      scene!.drawImage(background, 0, (1 - groundIn) * 24, width, height);
    }
    for (const p of plants) {
      const grow = ease((intro - p.delay) / 1.4);
      if (grow <= 0) continue;
      const phase = time * 0.79 + p.x * 0.004;
      const wind = sin(phase) + 0.48 * sin(p.phase + 1.46 * time);
      const d = hypot(cursorX - p.x, cursorY - p.y);
      const bend = 0.017 * wind + breeze * 0.046 * max(0, 1 - d / (height * 0.65));
      const rise = (1 - grow) * height * 0.12;
      scene!.globalAlpha = p.opacity * grow;
      scene!.save();
      scene!.translate(p.x + p.h * bend, p.y + rise);
      scene!.transform(1, 0, -bend, 1, 0, 0);
      scene!.drawImage(p.stalk, (-0.5 * p.stalk.width) / dpr, -18, p.stalk.width / dpr, p.stalk.height / dpr);
      scene!.restore();
      if (!p.flower) continue;
      const side = p.flower.width / dpr;
      const open = 0.6 + 0.4 * grow;
      scene!.save();
      scene!.translate(p.x + p.h * bend, p.y + rise);
      scene!.rotate(bend * 1.24 + (1 - grow) * 0.35);
      scene!.scale(open, open * (1 + 0.024 * sin(phase + p.phase)));
      scene!.drawImage(p.flower, -side / 2, -side / 2, side, side);
      scene!.restore();
    }
    type(scene!, max(7, 11 * scale));
    for (const m of dust) {
      scene!.globalAlpha = (0.3 + 0.28 * sin(m.phase + time * 1.4)) * groundIn;
      glyph(scene!, m.char, m.x + 11 * sin(m.phase + time * 0.42), (m.y + height - ((time * (3 + m.phase)) % height)) % height, m.ink);
    }
    scene!.globalAlpha = 1;
  }

  function fit() {
    const box = canvas.getBoundingClientRect();
    const w = round(box.width), h = round(box.height);
    if (!w || !h || (w === width && h === height)) return;
    width = w; height = h;
    dpr = min(window.devicePixelRatio || 1, 2);
    scale = min(1.25, height / 640);
    canvas.width = round(w * dpr);
    canvas.height = round(h * dpr);
    scene!.setTransform(dpr, 0, 0, dpr, 0, 0);
    arrange();
    draw();
  }

  let frame = 0, last = 0, visible = true;
  function tick(now: number) {
    if (!last) last = now;
    if (now - last >= 1000 / 30) {
      const dt = min(0.1, (now - last) / 1000);
      time += dt;
      intro += dt;
      last = now;
      breeze *= 0.91;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  const run = () => {
    cancelAnimationFrame(frame);
    last = 0;
    if (!opts.reducedMotion && visible && !document.hidden) frame = requestAnimationFrame(tick);
  };

  const onMove = (e: PointerEvent) => {
    const box = canvas.getBoundingClientRect();
    cursorX = e.clientX - box.left;
    cursorY = e.clientY - box.top;
    breeze = max(-1, min(1, breeze + (e.movementX || 0) * 0.012));
  };
  const sizer = new ResizeObserver(() => fit());
  const seen = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; run(); });
  sizer.observe(canvas);
  seen.observe(canvas);
  document.addEventListener('visibilitychange', run);
  if (!opts.reducedMotion) window.addEventListener('pointermove', onMove, { passive: true });
  fit();
  run();

  return () => {
    cancelAnimationFrame(frame);
    sizer.disconnect();
    seen.disconnect();
    document.removeEventListener('visibilitychange', run);
    window.removeEventListener('pointermove', onMove);
    for (const p of plants) { p.stalk.width = 0; if (p.flower) p.flower.width = 0; }
    if (background) background.width = 0;
  };
}
