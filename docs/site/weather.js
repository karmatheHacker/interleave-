// Distance runs from the night sky through the hanging flowers to the near grass.
mountScene('weather', function weather(canvas, surface, coarse) {
  'use strict';
  const g = canvas.getContext('2d', { alpha: true });
  if (!g) return;
  const { PI, sin, cos, min, max, abs, sqrt, floor, round } = Math;
  const turn = PI * 2, honey = '#ffa461', lilac = '#e0c5ff', moon = '#fff8e9';
  const wrap = (x, extent) => x - extent * floor(x / extent);
  const clamp = x => max(0, min(1, x));
  let seed = 2873;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }

  // Bake the bloom and stippled silk once. No filters or texture reads per frame.
  function paintSprite(paint) {
    const tile = surface();
    tile.width = tile.height = 96;
    const brush = tile.getContext('2d');
    brush.translate(48, 48);
    paint(brush);
    return tile;
  }
  function lamp(color) {
    return paintSprite(b => {
      const halo = b.createRadialGradient(0, 0, 0, 0, 0, 48);
      for (const [position, alpha] of [[0,'ee'],[.07,'b8'],[.17,'52'],[.43,'1d'],[1,'00']]) {
        halo.addColorStop(position, color + alpha);
      }
      b.fillStyle = halo;
      b.fillRect(-48, -48, 96, 96);
    });
  }
  const gold = lamp(honey), silver = lamp(lilac);
  const glint = paintSprite(b => {
    b.drawImage(silver, -48, -48);
    b.fillStyle = moon;
    for (let i = 0; i < 4; i++) {
      b.beginPath();
      b.moveTo(-6, 0);
      b.quadraticCurveTo(-2, -3, 0, i % 2 ? -23 : -40);
      b.quadraticCurveTo(2, -3, 6, 0);
      b.fill();
      b.rotate(PI / 2);
    }
  });
  const petals = [false, true].map(back => paintSprite(b => {
    const wash = b.createLinearGradient(-16, -30, 12, 36);
    wash.addColorStop(0, back ? '#d0a1ed' : '#fff3ff');
    wash.addColorStop(.45, back ? '#a67cc9' : lilac);
    wash.addColorStop(1, back ? '#644781' : '#9770d0');
    b.beginPath();
    b.moveTo(0, 41);
    b.bezierCurveTo(-4, 27, -32, -1, -23, -27);
    b.quadraticCurveTo(-16, -46, 1, -31);
    b.bezierCurveTo(9, -44, 26, -38, 25, -14);
    b.bezierCurveTo(25, 3, 5, 19, 0, 41);
    b.clip();
    b.fillStyle = wash;
    b.globalAlpha = .65;
    b.fillRect(-32, -48, 64, 96);
    // Ribs fan out from the short, pointed base. Flecks gather at each fold.
    for (let i = 0; i < 280; i++) {
      const t = random(), rib = i % 7 - 3;
      const x = rib * t * (12 - 5 * t) + (random() - .5) * 6;
      b.fillStyle = i % 4 === 0 ? '#704993' : moon;
      b.globalAlpha = .18 + .7 * random();
      b.fillRect(x, 39 - 79 * t, 1.5, 2 + random() * 2);
    }
  }));

  let w = 0, h = 0, ratio = 1, time = 0, distance = 0, goal = 0;
  let shown = false, playing = false, dirty = true, frame = 0, last = 0;
  let pointerX = 0, pointerY = 0, attraction = 0, pull = 0, breeze = 0;
  let stars, motes, flowers, flies;
  function scatter() {
    seed = 13629;
    const area = min(1.5, max(.35, w * h / 1100000)) * (coarse ? .8 : 1);
    const group = (n, make) => Array.from({ length: round(area * n) }, (_, i) => make(i));
    stars = group(161, i => {
      const x = random();
      // A broken ribbon of stars above the tree line, with a few isolated outliers.
      const y = i % 3 ? random() : .27 - .14 * sin(4 * x) + (random() + random() - 1) * .21;
      return { x, y, phase: random() * turn, size: .5 + random() * 1.25, sharp: i % 17 === 0 };
    });
    motes = group(94, () => ({
      x: random(), y: random(), z: random(), phase: random() * turn,
      color: random() < .58 ? honey : moon
    }));
    flowers = group(24, i => ({
      x: random(), y: random(), z: (i + random()) / round(area * 24),
      phase: random() * turn, azimuth: random() * turn, rate: .65 + .71 * random()
    }));
    // Loose courtship pairs exchange light along slightly different flight paths.
    flies = group(12, i => {
      const x = i % 2 ? .61 + .37 * random() : .03 + .37 * random();
      return { x, y: .26 + random() * .72, phase: random() * turn,
        z: .18 + .82 * random(), rhythm: .72 + random() * .45, pair: i % 3 !== 0 };
    });
  }
  function light(sprite, x, y, radius, alpha) {
    g.globalAlpha = alpha;
    g.drawImage(sprite, x - radius, y - radius, radius * 2, radius * 2);
  }
  // Keep the central reading area quiet, especially on a narrow screen.
  function edge(x) {
    return .34 + .66 * clamp((abs(x / w - .5) - .13) * 3.7);
  }
  function proximity(x, y) {
    if (pull < .001) return 0;
    const dx = pointerX - x, dy = pointerY - y;
    return pull * clamp(1 - (dx * dx + dy * dy) / (coarse ? 22500 : 57600)) ** 2;
  }
  function sky() {
    g.fillStyle = moon;
    for (const s of stars) {
      const x = s.x * w, y = wrap((s.y - distance * .032) * h, h);
      const pulse = .5 + .5 * sin(s.phase + time * (.7 + .45 * s.size));
      if (s.sharp) light(glint, x, y, 4 + 8 * pulse, (.23 + .64 * pulse) * edge(x));
      g.globalAlpha = (.16 + .37 * pulse) * edge(x);
      g.fillRect(x, y, s.size, s.size);
    }
    // A single, brief streak with a fading granular train.
    const passage = (time + 9) / 18;
    const t = (passage - floor(passage)) * 11;
    if (t > 1) return;
    const side = floor(passage) % 2 ? -1 : 1, fade = sin(PI * t);
    const span = min(w * .43, 510);
    const x = (side > 0 ? .19 : .83) * w + side * t * span;
    const y = (.02 + .07 * (floor(passage) % 3)) * h + t * span * .46;
    const tail = min(126, span * t);
    for (let i = 1; i < tail; i++) {
      const u = i / tail;
      g.globalAlpha = fade * (1 - u) ** 2 * .78;
      g.fillRect(x - i * side, y - i * .46 + sin(i * 1.3) * u * u * 4, 1.25, 1.1);
    }
    light(glint, x, y, 13, fade * .86);
  }
  function firefly(f, companion) {
    const z = f.z * (companion ? .71 : 1);
    const phase = f.phase + time * f.rhythm;
    const orbit = phase + companion * 2.7;
    const radius = min(w * .075, 75) * (.55 + z * .55);
    let x = f.x * w + radius * (sin(phase * .55) + .55 * cos(orbit));
    let y = wrap(f.y * h - distance * h * (.095 + f.z * .15) + 70, h + 140) - 70;
    y += radius * (.34 * sin(orbit * 1.62) + .32 * cos(phase * .68));
    const reach = proximity(x, y);
    x += reach * (pointerX - x) * .72;
    y += reach * (pointerY - y) * .72;
    const pulse = (.5 + .5 * sin(phase * 2.23 - companion * 1.5)) ** 3;
    const size = .66 + z + pulse * .68;
    const intensity = min(1, (.28 + pulse * .72 + reach * .45) * (.55 + .45 * edge(x)));
    light(gold, x, y, size * 15, intensity * .94);
    g.globalAlpha = intensity;
    g.fillStyle = '#ffdfa0';
    g.beginPath();
    g.ellipse(x, y, size, size * .7, sin(orbit), 0, turn);
    g.fill();
    g.fillStyle = moon;
    g.fillRect(x - .75, y - .75, 1.5, 1.5);
    // Catch the light on paired wings for a few frames at each peak.
    const spread = (1 + .42 * sin(14 * phase)) * size;
    g.globalAlpha = intensity * .57;
    for (const side of [-1, 1]) {
      g.beginPath();
      g.ellipse(x + side * spread, y - size, spread, .48, side * .67, 0, turn);
      g.fill();
    }
  }
  function petal(p) {
    const z = p.z, phase = p.phase + time * p.rate;
    const fall = time * (9 + z * 29) - distance * h * (.12 + .44 * z);
    const y = wrap(p.y * h + fall + sin(phase * 1.64) * 9 + 36, h + 72) - 36;
    const gust = sin(phase * .78) * 35 + 27 * cos(time * .46 + p.y * 5);
    let x = wrap(p.x * w + time * (5 + z * 8) + gust + 50, w + 100) - 50;
    const reach = proximity(x, y);
    x += reach * (breeze * 33 + (pointerX - x) * .26);
    const roll = p.azimuth + .55 * phase + .71 * sin(phase) + breeze * reach;
    const yaw = phase * 1.7 + .68 * sin(phase * .71);
    const pitch = .84 * sin(phase * .86 + p.azimuth);
    const size = (9 + 22 * z * z) * (coarse ? .82 : 1);
    const front = cos(yaw), across = sin(yaw);
    const visibility = (.44 + z * .52) * edge(x);
    g.save();
    g.translate(x, y + reach * (pointerY - y) * .26);
    g.rotate(roll);
    g.scale(size / 96, size / 96);
    // Project the two cupped halves about the central rib, far side first.
    for (let i = 0; i < 2; i++) {
      const sign = (i ? -1 : 1) * (across < 0 ? -1 : 1);
      const fold = .36 * sign, face = front + fold * across;
      const start = sign < 0 ? 0 : 48;
      g.save();
      g.transform(face, (across - fold * front) * sin(pitch), 0, cos(pitch), 0, 0);
      g.globalAlpha = visibility * (.64 + .34 * abs(face));
      g.drawImage(petals[face < 0 ? 1 : 0], start, 0, 48, 96, start - 48, -48, 48, 96);
      g.restore();
    }
    g.restore();
  }
  function draw() {
    g.clearRect(0, 0, w, h);
    sky();
    for (const m of motes) {
      const phase = time * (.42 + m.z * .45) + m.phase;
      const x = wrap(m.x * w + 17 * sin(phase) + time * m.z * 7, w);
      const y = wrap(m.y * h + 11 * cos(phase) - time * (4 + m.z * 6) - distance * h * (.04 + .3 * m.z), h);
      const attraction = proximity(x, y);
      const size = .65 + m.z * 1.2;
      g.globalAlpha = edge(x) * (.39 + .26 * sin(phase * 1.86));
      g.fillStyle = m.color;
      g.fillRect(x + attraction * (pointerX - x) * .44, y + attraction * (pointerY - y) * .44, size, size);
    }
    for (const f of flies) {
      firefly(f, 0);
      if (f.pair) firefly(f, 1);
    }
    for (const p of flowers) petal(p);
    g.globalAlpha = 1;
  }

  function tick(now) {
    const dt = now - last;
    if (dt >= 1000 / 24) {
      last = now;
      const seconds = min(.1, dt / 1000);
      time += seconds;
      distance += (goal - distance) * (1 - Math.exp(-7 * seconds));
      pull += (attraction - pull) * (1 - Math.exp(-6 * seconds));
      attraction *= Math.exp(-.66 * seconds);
      breeze *= Math.exp(-2.2 * seconds);
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    if (!shown || !w || !h) {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      return;
    }
    if (dirty) {
      distance = goal;
      draw();
      dirty = false;
    }
    if (playing && !frame) {
      last = 0;
      frame = requestAnimationFrame(tick);
    } else if (!playing && frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
  }
  return {
    size([width, height, dpr]) {
      const density = min(dpr, coarse ? 1.5 : 1.75, sqrt(2450000 / (width * height)));
      if (!width || !height || (w === width && h === height && density === ratio)) return;
      w = width;
      h = height;
      ratio = density;
      canvas.width = round(w * ratio);
      canvas.height = round(h * ratio);
      g.setTransform(ratio, 0, 0, ratio, 0, 0);
      scatter();
      dirty = true;
      sync();
    },
    visible(value) { shown = value; sync(); },
    motion(value) { playing = value; sync(); },
    journey(value) { if (Number.isFinite(value)) goal = value; },
    point([x, y, dx]) {
      if (!playing || !shown) return;
      pointerX = x;
      pointerY = y;
      attraction = 1;
      breeze = max(-1, min(1, breeze + .014 * dx));
    },
    leave() { attraction = 0; }
  };
});
