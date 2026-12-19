import { useEffect, useState } from 'react';
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useScroll,
  useTransform,
  type Variants,
} from 'motion/react';
import { AsciiGarden } from './AsciiGarden';
import { GlassButton } from './LiquidGlass';

const TITLE = 'Interleave';
const TAGLINE = 'A pause is not a person. Can timing alone tell you whether a human is steering an AI agent?';

const ease = [0.22, 1, 0.36, 1] as const;

const letters: Variants = {
  hidden: { opacity: 0, y: '0.35em', filter: 'blur(12px)' },
  show: (i: number) => ({
    opacity: 1,
    y: 0,
    filter: 'blur(0px)',
    transition: { delay: 0.25 + i * 0.045, duration: 0.9, ease },
  }),
};

const fadeUp: Variants = {
  hidden: { opacity: 0, y: 18, filter: 'blur(6px)' },
  show: (d: number) => ({ opacity: 1, y: 0, filter: 'blur(0px)', transition: { delay: d, duration: 0.9, ease } }),
};

/** Resolve once the display fonts are ready (or after a timeout), so the intro never animates a fallback font. */
function useFontsReady(timeoutMs = 2500) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let done = false;
    const finish = () => { if (!done) { done = true; setReady(true); } };
    const t = window.setTimeout(finish, timeoutMs);
    Promise.all([
      document.fonts.load('400 120px "UT Bagh Display"'),
      document.fonts.load('500 24px "Astrel Madesly"'),
    ]).then(finish, finish);
    return () => window.clearTimeout(t);
  }, [timeoutMs]);
  return ready;
}

export function Hero() {
  const reduced = useReducedMotion();
  const ready = useFontsReady();

  // pointer, normalised -1..1, smoothed
  const px = useMotionValue(0);
  const py = useMotionValue(0);
  const spx = useSpring(px, { stiffness: 60, damping: 20 });
  const spy = useSpring(py, { stiffness: 60, damping: 20 });

  // depth: photo drifts opposite the pointer, headline tilts toward it
  const bgX = useTransform(spx, (v) => `${v * -1.2}%`);
  const bgY = useTransform(spy, (v) => `${v * -1.2}%`);
  const tiltX = useTransform(spy, (v) => v * -4);
  const tiltY = useTransform(spx, (v) => v * 6);
  const headX = useTransform(spx, (v) => v * 10);
  const headY = useTransform(spy, (v) => v * 6);

  // scrolling away: the headline lifts and fades, the photo sinks and darkens
  const { scrollY } = useScroll();
  const outY = useTransform(scrollY, [0, 900], [0, -140]);
  const outO = useTransform(scrollY, [0, 520], [1, 0]);
  const bgScale = useTransform(scrollY, [0, 900], [1.04, 1.16]);
  const bgDim = useTransform(scrollY, [0, 800], [0, 0.7]);

  useEffect(() => {
    if (reduced) return;
    const onMove = (e: PointerEvent) => {
      px.set((e.clientX / window.innerWidth) * 2 - 1);
      py.set((e.clientY / window.innerHeight) * 2 - 1);
    };
    const onLeave = () => { px.set(0); py.set(0); };
    window.addEventListener('pointermove', onMove, { passive: true });
    document.addEventListener('pointerleave', onLeave);
    return () => {
      window.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerleave', onLeave);
    };
  }, [reduced, px, py]);

  return (
    <section className="hero" id="top" aria-labelledby="hero-title">
      <motion.picture
        className="hero__bg"
        style={reduced ? undefined : { x: bgX, y: bgY, scale: bgScale }}
        initial={reduced ? false : { opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 2.2, ease }}
      >
        <source
          type="image/webp"
          srcSet="/assets/img/hero-960.webp 960w, /assets/img/hero-1600.webp 1600w, /assets/img/hero-2400.webp 2400w, /assets/img/hero-3200.webp 3200w"
          sizes="100vw"
        />
        <img src="/assets/img/hero-1600.jpg" alt="" width={1600} height={1200} fetchPriority="high" decoding="async" />
      </motion.picture>

      <div className="hero__scrim" aria-hidden="true" />
      <motion.div className="hero__dim" aria-hidden="true" style={{ opacity: reduced ? 0 : bgDim }} />
      <AsciiGarden />

      <motion.div className="hero__content" style={reduced ? undefined : { y: outY, opacity: outO }}>
        <motion.div
          className="hero__headline"
          style={reduced ? undefined : { rotateX: tiltX, rotateY: tiltY, x: headX, y: headY }}
        >
          <h1 id="hero-title" className="hero__title" aria-label={TITLE}>
            {TITLE.split('').map((ch, i) => (
              <motion.span
                key={i}
                className="hero__letter"
                aria-hidden="true"
                variants={letters}
                custom={i}
                initial={reduced ? false : 'hidden'}
                animate={ready ? 'show' : 'hidden'}
              >
                {ch}
              </motion.span>
            ))}
          </h1>
          <motion.p
            className="hero__tagline"
            variants={fadeUp}
            custom={0.85}
            initial={reduced ? false : 'hidden'}
            animate={ready ? 'show' : 'hidden'}
          >
            {TAGLINE}
          </motion.p>
        </motion.div>

        <nav className="hero__ctas" aria-label="Primary">
          <GlassButton href="#cli" tone="tinted" delay={1.08} ready={ready}>npx interleave</GlassButton>
          <GlassButton href="#results" delay={1.2} ready={ready}>See the evidence</GlassButton>
        </nav>
      </motion.div>

      <motion.a
        href="#why"
        className="cue"
        aria-label="Scroll to the story"
        style={reduced ? undefined : { opacity: outO }}
      >
        <span>Scroll</span><i />
      </motion.a>
    </section>
  );
}
