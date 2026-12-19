// Cosmos at dusk. Project the petal surfaces onto a type grid once per size.
mountScene('garden',function garden(canvas, surface){
  'use strict';
  const scene = canvas && canvas.getContext('2d');
  if (!scene) return;
  const { cos, sin, PI, min, max, round, hypot } = Math;
  let givenWidth=0,givenHeight=0,ratio=1;
  const violet = ['#705777', '#765a99', '#9472c3', '#a88be3', '#bea1ff', '#cdb9ff', '#ded0ff', '#f7eeff'];
  const pearl = ['#886989', '#887598', '#aa91ad', '#c4b3c9', '#e1d1dd', '#f4e6e5', '#fff5e9', '#fffdfa'];
  const pollen = ['#d86441', '#ff8454', '#ff9962', '#ffc38d', '#fff1c8'];
  const leaf = ['#504365', '#66597e', '#806a99', '#9e86b2', '#c3a7d5'];
  const pick = (list) => list[Math.floor(random() * list.length)];
  let seed, width, height, dpr, scale;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  function layer(w, h) {
    const c = surface();
    c.width = Math.ceil(w * dpr);
    c.height = Math.ceil(h * dpr);
    const g = c.getContext('2d');
    g.scale(dpr, dpr);
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    return g;
  }
  function type(g, size, bold = true) {
    g.font = (bold ? 'bold ' : '') + size + 'px "Courier New", monospace';
  }
  function glyph(g, letter, x, y, color) {
    g.fillStyle = color;
    g.fillText(letter, x, y);
  }
  function halo(g, r, color) {
    const light = g.createRadialGradient(0, 0, 0, 0, 0, r);
    light.addColorStop(0, color);
    light.addColorStop(1, color.slice(0, 7) + '00');
    g.fillStyle = light;
    g.fillRect(-r, -r, r * 2, r * 2);
  }

  function blossom(r, view, angle, colors, petals, cup) {
    const half = Math.ceil(1.22 * r + 4);
    const g = layer(half * 2, half * 2);
    g.translate(half, half);
    const font = max(5.5, min(9.2, r * .055));
    const dx = font * .6, dy = font * .86;
    const pitch = Math.sqrt(1 - view * view);
    const step = 2 * PI / petals;
    const grid = new Map();
    const phase = random() * step;
    // Overlap is resolved in depth so near petals hide the backs of their neighbours.
    for (let k = 0; k < petals; k++) {
      const a = k * step + phase + (random() - .5) * .15;
      const reach = .9 + random() * .15;
      const breadth = (1.52 + .31 * random()) / petals;
      const fold = cup + .14 * (random() - .5);
      const turn = random() * .32 - .16;
      const shade = random() * .2 - .1;
      const n = Math.ceil(r / dx * 2.5);
      for (let i = 0; i <= n; i++) {
        const t = i / n;
        const wide = breadth * Math.pow(sin(PI * (.96 * t ** 1.54 + .03)), .58);
        const count = Math.ceil(wide * n);
        for (let j = -count; j <= count; j++) {
          const v = j / count;
          const scallop = .021 * cos(3 * PI * v) + .084 * v * v;
          const u = .09 + t * (reach - .09 - scallop);
          const w = wide * v + turn * t * (1 - t);
          const x = u * cos(a) - w * sin(a);
          const y = u * sin(a) + w * cos(a);
          const z = t * (fold + .055 * v * v + turn * v + .028 * cos(3 * PI * v))
            + .045 * sin(t * PI * 1.6);
          const h = y * view - z * pitch;
          const depth = y * pitch + z * view;
          const col = round((x * cos(angle) - h * sin(angle)) * r / dx);
          const row = round((x * sin(angle) + h * cos(angle)) * r / dy);
          const key = col + row * 4096;
          const front = grid.get(key);
          if (front && depth <= front.depth) continue;
          const ridge = cos(11 * v + .6 * sin(t * 4));
          const light = .2 + .58 * t + .17 * ridge + .13 * sin(v * 25)
            + shade - .095 * x - .08 * y + .06 * v * v;
          grid.set(key, {col, row, light, depth, t, edge: i === n || Math.abs(v) === 1});
        }
      }
    }
    g.fillStyle = '#0c0c10';
    for (const {col, row} of grid.values()) {
      g.fillRect((col - .5) * dx, (row - .5) * dy, dx + .9, dy + .9);
    }
    halo(g, half, colors[3] + '24');
    type(g, font);
    const letters = ['.:,','~:!','i;=','+x/', 'vta','xXo','a%#','&@M'];
    for (const {col, row, light, t, edge} of grid.values()) {
      if (edge && random() < .16) continue;
      const density = min(7, max(0, round(7 * light + random() * 1.7 - .85)));
      const ink = colors[min(7, density + (t < .5 ? 1 : 0))];
      glyph(g, pick(letters[density]), col * dx, row * dy, ink);
    }
    // A phyllotactic disk of tiny florets beneath the taller pollen-bearing tips.
    g.rotate(angle);
    const core = .174 * r, oval = .52 + view * .48;
    g.translate(0, -core * pitch * .48);
    halo(g, core * 1.8, '#ff733438');
    g.fillStyle = '#63271c';
    g.beginPath();
    g.ellipse(0, 0, core, core * oval, 0, 0, 2 * PI);
    g.fill();
    const dots = max(12, round(core * core / (font * .32) ** 2));
    type(g, font);
    for (let i = 0; i < dots; i++) {
      const a = i * 2.399963, t = Math.sqrt(i / dots);
      const tone = min(4, Math.floor(t * 3.1 + random() * 1.3));
      glyph(g, pick('o*+%#'), core * t * cos(a), core * t * sin(a) * oval, pollen[tone]);
    }
    for (let i = 0; i < core * 1.3; i++) {
      const a = i * 2.399963, d = core * (1.04 + random() * .33);
      glyph(g, pick('.!+*'), cos(a) * d, sin(a) * d * oval - 2, pick(pollen.slice(2)));
    }
    return g.canvas;
  }

  // Draw curved strokes using punctuation and fan out the compound leaves in pairs.
  function stroke(g, x, y, vx, vy, bow, ink, grass = false) {
    const length = hypot(vx, vy);
    const n = Math.ceil(length / (grass ? 4 : 4.5));
    for (let i = 0; i <= n; i++) {
      const t = i / n, bend = bow * t * (1 - t);
      const dx = vx - vy / length * bow * (1 - 2 * t);
      const dy = vy + vx / length * bow * (1 - 2 * t);
      const ch = Math.abs(dx) < .26 * Math.abs(dy) ? '|' :
        Math.abs(dy) < .35 * Math.abs(dx) ? '-' : dx * dy < 0 ? '/' : '\\';
      glyph(g, grass && i === n ? "'" : ch, x + vx * t - vy / length * bend, y + vy * t + vx / length * bend, ink);
    }
  }
  function frond(g, x, y, dir, size, pale) {
    const vx = dir * size, vy = -size * (.55 + random() * .54);
    const bow = -size * dir * .67;
    const length = hypot(vx, vy);
    type(g, max(6, 8 * scale));
    stroke(g, x, y, vx, vy, bow, pale ? leaf[3] : leaf[1], true);
    for (let k = 0; k < 16; k++) {
      const t = .08 + k * .055, sign = k % 2 ? -1 : 1;
      const arc = bow * t * (1 - t) / length;
      const u = x + vx * t - vy * arc, v = y + vy * t + vx * arc;
      const a = Math.atan2(vy, vx) + sign * (.44 + .6 * (1 - t));
      const reach = (.27 + .25 * random()) * size * (1 - .72 * t);
      stroke(g, u, v, cos(a) * reach, sin(a) * reach, -dir * reach * .45, leaf[round(random() * 2) + (pale ? 1 : 0)], true);
    }
  }
  function spray(g, at, top, drift) {
    const x = at * width, y = top * height;
    const len = height - y;
    const bend = drift * height;
    const along = t => x + bend * (1 - (1 - t) ** 2);
    type(g, max(6, 9 * scale));
    for (let i = 0; i < len; i += 4) {
      const t = i / len;
      const slant = (1 - t) * 2 * bend / len;
      glyph(g, Math.abs(slant) < .32 ? '|' : slant < 0 ? '/' : '\\', along(t), y + i, leaf[2]);
    }
    for (let j = 0; j < 15; j++) {
      const t = (j / 15) ** 1.4 * .48;
      const side = j % 2 ? 1 : -1;
      const vx = side * (t + .05) * len * .29 - .035 * bend;
      const vy = -(.02 + t * .15 + .04 * random()) * len;
      const a = along(t), b = y + t * len;
      stroke(g, a, b, vx, vy, -side * len * .042, leaf[1], true);
      glyph(g, pick('i!~'), a + vx, b + vy, leaf[4]);
      glyph(g, pick('*o+'), a + vx + side * 2, b + vy - 4, pick([pearl[4], violet[4], violet[5]]));
    }
  }
  function stem(h, lean, curve, pale, isBud) {
    const margin = Math.ceil(max(24, h * .45) + Math.abs(lean) + Math.abs(curve));
    const g = layer(margin * 2, h + 24);
    g.translate(margin, 18);
    const x = t => t * lean + curve * sin(PI * t);
    for (let k = 0; k < 4; k++) {
      const t = .26 + k * .18 + random() * .1;
      const dir = k % 2 ? -1 : 1;
      frond(g, x(t), t * h, dir, (.14 + .13 * random()) * h, pale && k < 2);
    }
    type(g, max(7.5, scale * 10));
    for (let y = 0; y < h; y += 4.4) {
      const t = y / h, u = x(t);
      const slope = (x(t + .01) - u) / h * 100;
      const symbol = Math.abs(slope) < .35 ? pick('!|i') : slope < 0 ? '/' : '\\';
      glyph(g, symbol, u, y, leaf[pale ? 4 : 2]);
      if (pale) glyph(g, pick('|i:.'), u - 2, y + 1, leaf[1]);
    }
    if (isBud) {
      g.rotate(-lean / h - curve * 2 / h);
      type(g, max(6, 8 * scale));
      for (let y = 0; y < 4; y++) {
        for (let x = -1; x <= 1; x++) {
          glyph(g, pick('o*i/#'), x * (y === 3 ? 2 : 4), -4 * y, y > 1 ? violet[5] : leaf[3]);
        }
      }
    }
    return g.canvas;
  }

  let plants = [], dust = [], background;
  function arrange() {
    seed = 2386;
    plants = [];
    const small = width / height < 2;
    // x, y, radius relative to height, front-facing fraction, roll, color, stem offset.
    const specimens = small ? [
      [.005,.46,.142,.4,-.32,pearl,.09], [.86,.28,.14,.42,.36,violet,-.17],
      [.345,.3,.297,.83,-.12,violet,.14], [.72,.57,.26,.61,.41,pearl,-.08],
      [.14,.79,.18,.48,-.4,pearl,.11], [1.02,.85,.21,.74,.25,violet,-.12]
    ] : [
      [.024,.42,.137,.43,-.63,pearl,.12], [.323,.542,.122,.45,.22,pearl,-.04],
      [.55,.42,.13,.33,-.25,violet,.13], [.855,.51,.12,.62,-.42,pearl,.05],
      [.963,.29,.17,.45,.55,violet,-.15], [.414,.555,.224,.42,-.4,violet,.18],
      [.195,.324,.303,.84,-.34,violet,.105], [.728,.346,.273,.74,.47,pearl,-.21],
      [.054,.707,.215,.61,-.44,pearl,.19], [.552,.79,.193,.59,-.19,pearl,.075],
      [.892,.725,.244,.63,.23,violet,-.065], [.301,.862,.149,.46,.39,violet,-.06]
    ];
    function plant(x, y, radius, view, roll, colors, offset, opacity) {
      const h = height * (1 - y) + 10, r = height * radius * min(1.15, max(1, width / height / 2.7));
      const stalk = stem(h, offset * height, (random() - .5) * h * .34, opacity > .65, !radius);
      const flower = radius ? blossom(r, view, roll, colors, pick([8, 8, 9]), view < .5 ? .24 : .14) : null;
      plants.push({x: x * width, y: y * height, h, stalk, flower, opacity, phase: random() * 2 * PI});
    }
    const back = layer(width, height);
    for (let i = 0; i < (small ? 12 : 21); i++) {
      const x = random() * width, y = (.22 + random() * .66) * height;
      const h = height - y + 10;
      const sprig = stem(h, .44 * (random() - .5) * height, (random() - .5) * h * .34, false, true);
      back.globalAlpha = .22 + random() * .34;
      back.drawImage(sprig, x - .5 * sprig.width / dpr, y - 18, sprig.width / dpr, sprig.height / dpr);
      sprig.width = 0;
    }
    background = back.canvas;
    specimens.forEach((p, i) => plant(...p, i < (small ? 2 : 5) ? .55 : 1));
    back.globalAlpha = .74;
    const grasses = small
      ? [[.15,.57,.1],[.647,.265,-.15],[.87,.59,-.2]]
      : [[.114,.51,.09],[.36,.295,-.18],[.479,.66,.09],[.608,.24,-.126],
        [.648,.72,.12],[.814,.623,-.065],[.914,.24,.15],[.982,.46,-.12]];
    for (const args of grasses) spray(back, ...args);
    dust = Array.from({length: round(width / 11)}, () => ({
      x: random() * width, y: random() * height, phase: random() * 2 * PI,
      ink: pick([pearl[7], pollen[3], violet[6]]), char: pick('.....+:*')
    }));
  }

  let time = 0, near = false, play = false, frame = 0, last = 0;
  let cursorX = -10000, cursorY = 0, breeze = 0;
  function draw() {
    scene.clearRect(0, 0, width, height);
    scene.drawImage(background, 0, 0, width, height);
    for (const p of plants) {
      const phase = time * .79 + p.x * .004;
      const wind = sin(phase) + .48 * sin(p.phase + 1.46 * time);
      const d = hypot(cursorX - p.x, cursorY - p.y);
      const bend = .017 * wind + breeze * .046 * max(0, 1 - d / (height * .65));
      scene.globalAlpha = p.opacity;
      scene.save();
      scene.translate(p.x + p.h * bend, p.y);
      scene.transform(1, 0, -bend, 1, 0, 0);
      scene.drawImage(p.stalk, -.5 * p.stalk.width / dpr, -18, p.stalk.width / dpr, p.stalk.height / dpr);
      scene.restore();
      if (!p.flower) continue;
      const side = p.flower.width / dpr;
      scene.save();
      scene.translate(p.x + p.h * bend, p.y);
      scene.rotate(bend * 1.24);
      scene.scale(1, 1 + .024 * sin(phase + p.phase));
      scene.drawImage(p.flower, -side / 2, -side / 2, side, side);
      scene.restore();
    }
    type(scene, max(7, 11 * scale));
    for (const mote of dust) {
      scene.globalAlpha = .38 + .31 * sin(mote.phase + time * 1.4);
      glyph(scene, mote.char, mote.x + 11 * sin(mote.phase + time * .42),
        (mote.y + height - (time * (3 + mote.phase)) % height) % height, mote.ink);
    }
    scene.globalAlpha = 1;
  }
  function fit() {
    if (!near) return;
    const w=givenWidth,h=givenHeight;
    if (!w || !h || (width === w && height === h)) return;
    width = w;
    height = h;
    scale = min(1.25, height / 560);
    dpr = ratio;
    canvas.width = round(w * dpr);
    canvas.height = round(h * dpr);
    scene.setTransform(dpr, 0, 0, dpr, 0, 0);
    arrange();
    draw();
  }
  function tick(now) {
    if (!last) last = now;
    if (now - last >= 1000 / 24) {
      time += min(.1, (now - last) / 1000);
      last = now;
      breeze *= .91;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(frame);
    last = 0;
    if (play && near) frame = requestAnimationFrame(tick);
  }
  function visible(value) {
    near = value;
    fit();
    sync();
  }
  return {
    size([w,h,r]){givenWidth=w;givenHeight=h;ratio=r;fit()},
    visible,
    point([x,y,dx]){
      if(!play||!near)return;
      cursorX=x;cursorY=y;breeze=max(-1,min(1,breeze+dx*.012));
    },
    motion(on){play=on;sync()}
  };
});
