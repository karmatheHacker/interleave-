import { useEffect, useState } from 'react';
import { motion, useReducedMotion, useScroll, useSpring } from 'motion/react';

const LINKS = [
  ['cli', 'CLI'],
  ['why', 'Why'],
  ['idea', 'Idea'],
  ['results', 'Results'],
  ['log', 'Logging'],
  ['attack', 'Evasion'],
  ['failed', 'Negatives'],
  ['limits', 'Limits'],
] as const;

/** Floating glass pill with section links and a reading-progress line. */
export function Nav() {
  const reduced = useReducedMotion();
  const { scrollYProgress, scrollY } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 120, damping: 30 });
  const [shown, setShown] = useState(false);
  const [active, setActive] = useState('');

  useEffect(() => scrollY.on('change', (v) => setShown(v > window.innerHeight * 0.7)), [scrollY]);

  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setActive(e.target.id)),
      { rootMargin: '-45% 0px -50% 0px' },
    );
    LINKS.forEach(([id]) => { const el = document.getElementById(id); if (el) io.observe(el); });
    return () => io.disconnect();
  }, []);

  return (
    <>
      <motion.div className="progress" style={{ scaleX: reduced ? scrollYProgress : progress }} aria-hidden="true" />
      <motion.nav
        className="pill"
        aria-label="Sections"
        initial={false}
        animate={shown ? { y: 0, opacity: 1, scale: 1 } : { y: -40, opacity: 0, scale: 0.94 }}
        transition={{ type: 'spring', stiffness: 260, damping: 24 }}
        style={{ pointerEvents: shown ? 'auto' : 'none' }}
      >
        <span className="pill__rim" aria-hidden="true" />
        <a href="#top" className="pill__brand">Interleave</a>
        {LINKS.map(([id, label]) => (
          <a key={id} href={`#${id}`} className={active === id ? 'is-on' : undefined}>
            {active === id && <motion.span layoutId="pill-on" className="pill__on" transition={{ type: 'spring', stiffness: 380, damping: 32 }} />}
            <span>{label}</span>
          </a>
        ))}
      </motion.nav>
    </>
  );
}
