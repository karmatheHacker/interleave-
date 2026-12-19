import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { motion, useMotionValue, useReducedMotion, useSpring, type Variants } from 'motion/react';

/*
 * Liquid glass, after Apple's material:
 *  - refraction: a convex squircle lens bends the backdrop near the rim (SVG displacement map),
 *  - dispersion: red, green and blue are displaced by slightly different amounts at the edge,
 *  - reflection: a rim light and a top sheen that turn toward the pointer like a light source,
 *  - specular: a soft hotspot that follows the pointer across the surface,
 *  - liquidity: springy lean, swell on hover and squash on press.
 * Refraction through backdrop-filter: url() works in Chromium browsers. Safari and Firefox get
 * the same layers over a frosted backdrop instead.
 */

const REFRACTS = typeof navigator !== 'undefined' && /Chrome\/|Edg\//.test(navigator.userAgent) && !/Firefox\//.test(navigator.userAgent);

const BEZEL_MAX = 26; // px of curved rim
const IOR = 1.5;

/** Displacement map for a capsule lens: R/G hold x/y offsets, 128 is no shift. */
function lensMap(w: number, h: number, bezel: number) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const g = c.getContext('2d')!;
  const img = g.createImageData(w, h);
  const r = h / 2;
  const hx = w / 2 - r;
  const sdf = (x: number, y: number) => {
    const qx = Math.abs(x - w / 2) - hx;
    const qy = Math.abs(y - h / 2);
    return Math.hypot(Math.max(qx, 0), qy) + Math.min(Math.max(qx, qy - r), 0) - r;
  };
  // Squircle dome height and the sideways shift Snell's law gives at each depth into the rim.
  const height = (t: number) => Math.pow(1 - Math.pow(1 - t, 4), 0.25);
  const shift = (t: number) => {
    const e = 1e-3;
    const slope = (height(Math.min(1, t + e)) - height(Math.max(0, t - e))) / (2 * e);
    const theta = Math.min(Math.atan(slope), 1.45);
    const refracted = Math.asin(Math.sin(theta) / IOR);
    return Math.tan(theta - refracted);
  };
  const peak = shift(0.02);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const d = sdf(x + 0.5, y + 0.5);
      let ox = 0, oy = 0;
      if (d < 0 && -d < bezel) {
        const t = -d / bezel;
        const m = shift(t) / peak;
        const nx = sdf(x + 1.5, y + 0.5) - sdf(x - 0.5, y + 0.5);
        const ny = sdf(x + 0.5, y + 1.5) - sdf(x + 0.5, y - 0.5);
        const len = Math.hypot(nx, ny) || 1;
        // Sample toward the centre: the rim magnifies what lies just inside it.
        ox = (-nx / len) * m;
        oy = (-ny / len) * m;
      }
      img.data[i] = Math.round(128 + ox * 127);
      img.data[i + 1] = Math.round(128 + oy * 127);
      img.data[i + 2] = 128;
      img.data[i + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  return c.toDataURL();
}

function GlassFilter({ id, w, h, strength }: { id: string; w: number; h: number; strength: number }) {
  const bezel = Math.min(BEZEL_MAX, h * 0.48);
  const map = useMemo(() => (w > 0 && h > 0 ? lensMap(Math.round(w), Math.round(h), bezel) : ''), [w, h, bezel]);
  if (!map) return null;
  const s = strength;
  const channel = (name: string, scale: number, matrix: string) => (
    <>
      <feDisplacementMap in="soft" in2="lens" scale={scale} xChannelSelector="R" yChannelSelector="G" result={`${name}Shift`} />
      <feColorMatrix in={`${name}Shift`} type="matrix" values={matrix} result={name} />
    </>
  );
  return (
    <svg className="glass-defs" aria-hidden="true" focusable="false" width="0" height="0">
      <filter id={id} x="0" y="0" width={w} height={h} filterUnits="userSpaceOnUse" colorInterpolationFilters="sRGB">
        <feImage href={map} x="0" y="0" width={w} height={h} preserveAspectRatio="none" result="lens" />
        <feGaussianBlur in="SourceGraphic" stdDeviation="0.6" result="soft" />
        {channel('red', s, '1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0')}
        {channel('green', s * 0.93, '0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0')}
        {channel('blue', s * 0.86, '0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0')}
        <feBlend in="red" in2="green" mode="screen" result="rg" />
        <feBlend in="rg" in2="blue" mode="screen" result="rgb" />
        <feColorMatrix in="rgb" type="saturate" values="1.45" />
      </filter>
    </svg>
  );
}

const enter: Variants = {
  hidden: { opacity: 0, y: 22, scale: 0.92 },
  show: (d: number) => ({
    opacity: 1,
    y: 0,
    scale: 1,
    transition: { delay: d, type: 'spring', stiffness: 170, damping: 17, mass: 0.9 },
  }),
};

export function GlassButton({
  href,
  onClick,
  pressed,
  size: scale = 'md',
  tone = 'clear',
  children,
  delay = 0,
  ready = true,
  enterOnView = false,
}: {
  href?: string;
  onClick?: () => void;
  pressed?: boolean;
  size?: 'sm' | 'md';
  tone?: 'clear' | 'tinted';
  children: ReactNode;
  delay?: number;
  ready?: boolean;
  enterOnView?: boolean;
}) {
  const reduced = useReducedMotion();
  const ref = useRef<HTMLElement>(null);
  const id = `glass-${useId().replace(/[^a-zA-Z0-9-]/g, '')}`;
  const [size, setSize] = useState({ w: 0, h: 0 });

  // magnetic lean
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const sx = useSpring(x, { stiffness: 240, damping: 16, mass: 0.45 });
  const sy = useSpring(y, { stiffness: 240, damping: 16, mass: 0.45 });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.offsetWidth, h: el.offsetHeight }));
    ro.observe(el);
    // The light source follows the pointer anywhere on the page.
    const onMove = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      const angle = (Math.atan2(e.clientY - cy, e.clientX - cx) * 180) / Math.PI + 90;
      el.style.setProperty('--light', `${angle}deg`);
      el.style.setProperty('--mx', `${((e.clientX - r.left) / r.width) * 100}%`);
      el.style.setProperty('--my', `${((e.clientY - r.top) / r.height) * 100}%`);
    };
    if (!reduced) window.addEventListener('pointermove', onMove, { passive: true });
    return () => {
      ro.disconnect();
      window.removeEventListener('pointermove', onMove);
    };
  }, [reduced]);

  const isLink = href !== undefined;
  const Comp = (isLink ? motion.a : motion.button) as typeof motion.a;
  const refract = REFRACTS && size.w > 0;
  const strength = Math.min(90, size.h * (size.h < 46 ? 1.1 : 1.45));
  const backdrop = refract
    ? `url(#${id}) blur(0.4px) saturate(1.5) brightness(1.06)`
    : 'blur(14px) saturate(1.8) brightness(1.06)';

  return (
    <>
      {refract && <GlassFilter id={id} w={size.w} h={size.h} strength={strength} />}
      <Comp
        ref={ref as never}
        {...(isLink ? { href } : { type: 'button', onClick, 'aria-pressed': pressed })}
        className={`glass glass--${tone} glass--${scale}${pressed ? ' is-on' : ''}`}
        data-refract={refract ? '' : undefined}
        variants={enter}
        custom={delay}
        initial={reduced ? false : 'hidden'}
        {...(enterOnView ? { whileInView: 'show', viewport: { once: true, margin: '-40px' } } : { animate: ready ? 'show' : 'hidden' })}
        style={{ x: reduced ? 0 : sx, y: reduced ? 0 : sy, backdropFilter: backdrop, WebkitBackdropFilter: backdrop }}
        whileHover={reduced ? undefined : { scale: 1.045, transition: { type: 'spring', stiffness: 320, damping: 14 } }}
        whileTap={reduced ? undefined : { scaleX: 1.08, scaleY: 0.92, transition: { type: 'spring', stiffness: 520, damping: 15 } }}
        onPointerMove={(e) => {
          if (reduced) return;
          const r = e.currentTarget.getBoundingClientRect();
          x.set((e.clientX - (r.left + r.width / 2)) * 0.22);
          y.set((e.clientY - (r.top + r.height / 2)) * 0.3);
        }}
        onPointerLeave={() => { x.set(0); y.set(0); }}
        {...(href?.startsWith('http') ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
      >
        <span className="glass__tint" aria-hidden="true" />
        <span className="glass__sheen" aria-hidden="true" />
        <span className="glass__spec" aria-hidden="true" />
        <span className="glass__rim" aria-hidden="true" />
        <span className="glass__label">{children}</span>
      </Comp>
    </>
  );
}
