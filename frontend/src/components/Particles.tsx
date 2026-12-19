import { useEffect, useRef } from 'react';
import { useReducedMotion } from 'motion/react';

/*
 * Depth field of falling petals and pollen.
 *  back canvas  (behind content): far specks, mid-depth petals and pollen, sharp and small
 *  front canvas (over content):   a few large near petals, softly out of focus
 * Scrolling moves each layer at its own rate (parallax by depth); a fast scroll
 * flings the near petals off screen and stretches the mid glyphs into streaks.
 */

const ROSE = ['#de7a90', '#c9506f', '#eea7b4', '#ad3457'];
const IVORY = ['#f5e9da', '#e8d6c2', '#fffaf2'];
const POLLEN = ['#f7c27f', '#f0974e', '#fff0c9'];

type P = {
  x: number; y: number; z: number; // z: 0 far … 1 near
  vx: number; vy: number;
  rot: number; vr: number; flip: number; vf: number;
  size: number; color: string; seed: boolean; kind: 'dot' | 'glyph' | 'petal'; phase: number;
};

function rand(a: number, b: number) { return a + Math.random() * (b - a); }
function pick<T>(l: readonly T[]) { return l[Math.floor(Math.random() * l.length)]; }

function make(kind: P['kind'], w: number, h: number, anywhere = true): P {
  const z = kind === 'dot' ? rand(0, 0.3) : kind === 'glyph' ? rand(0.3, 0.7) : rand(0.8, 1);
  return {
    x: rand(-40, w + 40),
    y: anywhere ? rand(-40, h + 40) : rand(-120, -20),
    z,
    vx: rand(-6, 6),
    vy: 0,
    rot: rand(0, Math.PI * 2),
    vr: rand(-1.2, 1.2),
    flip: rand(0, Math.PI * 2),
    vf: rand(0.8, 2.2),
    size: kind === 'dot' ? rand(0.8, 2.2) : kind === 'glyph' ? rand(4, 8) : rand(14, 26),
    color: kind === 'dot' ? pick([...IVORY, ...POLLEN]) : kind === 'glyph' ? pick([...ROSE, ...ROSE, ...IVORY]) : pick([...ROSE, ...ROSE, ...IVORY]),
    seed: Math.random() < 0.45,
    kind,
    phase: rand(0, Math.PI * 2),
  };
}

/** A single cosmos petal, flipping in 3D by squashing its width. */
function petal(g: CanvasRenderingContext2D, p: P) {
  const s = p.size;
  g.save();
  g.translate(p.x, p.y);
  g.rotate(p.rot);
  g.scale(Math.max(0.12, Math.abs(Math.cos(p.flip))), 1);
  const grad = g.createLinearGradient(0, -s, 0, s);
  grad.addColorStop(0, '#fff2ec');
  grad.addColorStop(0.35, p.color);
  grad.addColorStop(1, '#5a1a2c');
  g.fillStyle = grad;
  g.beginPath();
  // notched tip like a cosmos petal
  g.moveTo(0, s);
  g.bezierCurveTo(s * 0.7, s * 0.55, s * 0.62, -s * 0.7, s * 0.28, -s);
  g.lineTo(0, -s * 0.78);
  g.lineTo(-s * 0.28, -s);
  g.bezierCurveTo(-s * 0.62, -s * 0.7, -s * 0.7, s * 0.55, 0, s);
  g.fill();
  g.restore();
}

export function Particles() {
  const back = useRef<HTMLCanvasElement>(null);
  const front = useRef<HTMLCanvasElement>(null);
  const reduced = useReducedMotion();

  useEffect(() => {
    const bc = back.current!, fc = front.current!;
    const bg = bc.getContext('2d')!, fg = fc.getContext('2d')!;
    let w = 0, h = 0, dpr = 1;
    let parts: P[] = [];

    const size = () => {
      w = window.innerWidth; h = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      for (const c of [bc, fc]) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
      bg.setTransform(dpr, 0, 0, dpr, 0, 0);
      fg.setTransform(dpr, 0, 0, dpr, 0, 0);
      const area = (w * h) / (1440 * 900);
      parts = [
        ...Array.from({ length: Math.round(220 * area) }, () => make('dot', w, h)),
        ...Array.from({ length: Math.round(110 * area) }, () => make('glyph', w, h)),
        ...Array.from({ length: Math.max(5, Math.round(13 * Math.sqrt(area))) }, () => make('petal', w, h)),
      ];
    };
    size();

    let lastY = window.scrollY, vel = 0, t = 0, last = 0, raf = 0;
    let mx = -9999, my = -9999;

    const draw = (dt: number) => {
      const sy = window.scrollY;
      let dy = sy - lastY;
      lastY = sy;
      // a jump (anchor link, reload) is not motion: reshuffle instead of flinging everything
      if (Math.abs(dy) > h * 0.6) {
        for (const p of parts) Object.assign(p, make(p.kind, w, h));
        dy = 0;
      }
      vel = vel * 0.82 + (dy / Math.max(dt, 1 / 120)) * 0.18; // px/s, smoothed
      t += dt;
      bg.clearRect(0, 0, w, h);
      fg.clearRect(0, 0, w, h);
      const streak = Math.min(1, Math.abs(vel) / 2400);

      for (const p of parts) {
        // fall speed and sway grow with nearness
        const fall = 10 + 70 * p.z * p.z;
        const sway = Math.sin(t * (0.5 + p.z) + p.phase) * (6 + 26 * p.z);
        // parallax: far layers barely move with the page, near ones overshoot it
        const parallax = 0.08 + 1.35 * p.z * p.z;
        p.vy += ((fall - p.vy) * 2.2 - vel * 0.012 * p.z) * dt;
        p.x += (p.vx + sway) * dt;
        p.y += p.vy * dt - dy * parallax;
        p.rot += p.vr * dt;
        p.flip += p.vf * dt;
        if (p.z > 0.6) {
          const d = Math.hypot(p.x - mx, p.y - my);
          if (d < 160) { const k = (1 - d / 160) * 220 * dt; p.x += ((p.x - mx) / (d || 1)) * k; p.y += ((p.y - my) / (d || 1)) * k; }
        }
        // recycle off-screen particles on the side they are heading toward
        const m = 60 + p.size * 2;
        if (p.y > h + m) Object.assign(p, make(p.kind, w, h, false), { y: -m - Math.random() * h * 0.25 });
        else if (p.y < -m - 40) Object.assign(p, make(p.kind, w, h, false), { y: h + m + Math.random() * h * 0.25 });
        if (p.x < -m) p.x = w + m; else if (p.x > w + m) p.x = -m;

        if (p.kind === 'dot') {
          bg.globalAlpha = 0.25 + 0.4 * p.z / 0.3 * (0.6 + 0.4 * Math.sin(t * 2 + p.phase));
          bg.fillStyle = p.color;
          bg.fillRect(p.x, p.y, p.size, p.size * (1 + streak * 6));
        } else if (p.kind === 'glyph') {
          // mid depth: small sharp petals and round pollen
          bg.globalAlpha = 0.45 + 0.6 * (p.z - 0.3);
          if (streak > 0.15) {
            bg.fillStyle = p.color;
            bg.globalAlpha *= 0.4;
            bg.fillRect(p.x, p.y, 1.2, -Math.sign(vel) * streak * 90 * p.z);
            bg.globalAlpha /= 0.4;
          }
          if (p.seed) {
            bg.fillStyle = p.color;
            bg.beginPath();
            bg.arc(p.x, p.y, p.size * 0.32, 0, Math.PI * 2);
            bg.fill();
          } else {
            petal(bg, p);
          }
        } else {
          fg.globalAlpha = 0.55 + 0.3 * (p.z - 0.8) / 0.2;
          petal(fg, p);
        }
      }
      bg.globalAlpha = 1;
      fg.globalAlpha = 1;
    };

    const loop = (now: number) => {
      const dt = last ? Math.min(0.05, (now - last) / 1000) : 1 / 60;
      last = now;
      draw(dt);
      raf = requestAnimationFrame(loop);
    };
    const run = () => {
      cancelAnimationFrame(raf);
      last = 0;
      if (reduced) { draw(0); return; }
      if (!document.hidden) raf = requestAnimationFrame(loop);
    };
    const onMove = (e: PointerEvent) => { mx = e.clientX; my = e.clientY; };
    const onResize = () => { size(); if (reduced) draw(0); };

    window.addEventListener('resize', onResize);
    window.addEventListener('pointermove', onMove, { passive: true });
    document.addEventListener('visibilitychange', run);
    run();
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('pointermove', onMove);
      document.removeEventListener('visibilitychange', run);
    };
  }, [reduced]);

  return (
    <>
      <canvas ref={back} className="depth depth--back" aria-hidden="true" />
      <canvas ref={front} className="depth depth--front" aria-hidden="true" />
    </>
  );
}
