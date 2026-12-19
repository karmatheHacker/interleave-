import { useEffect, useRef, useState, type ReactNode } from 'react';
import { animate, motion, useInView, useReducedMotion, useScroll, useTransform, type MotionValue } from 'motion/react';

import { ease } from './fmt';

/** Fade and lift into place when scrolled into view. */
export function Reveal({ children, delay = 0, y = 28, className, as = 'div' }: {
  children: ReactNode; delay?: number; y?: number; className?: string; as?: 'div' | 'p' | 'li' | 'span';
}) {
  const reduced = useReducedMotion();
  const C = motion[as] as typeof motion.div;
  return (
    <C
      className={className}
      initial={reduced ? false : { opacity: 0, y, filter: 'blur(8px)' }}
      // filter is dropped afterwards so glass inside can still see its backdrop
      whileInView={{ opacity: 1, y: 0, filter: 'blur(0px)', transitionEnd: { filter: 'none' } }}
      viewport={{ once: true, margin: '-12% 0px' }}
      transition={{ duration: 1, ease, delay }}
      style={{ willChange: 'transform' }}
    >
      {children}
    </C>
  );
}

/** Section header: display title and lede. */
export function Head({ title, lede }: { title: ReactNode; lede?: ReactNode }) {
  // the title floats on its own plane: it drifts against the scroll for depth
  const ref = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'end start'] });
  const y = useTransform(scrollYProgress, [0, 1], [56, -56]);
  const reduced = useReducedMotion();
  return (
    <header className="s-head" ref={ref}>
      <motion.div style={reduced ? undefined : { y }}>
        <Reveal delay={0.06}><h2 className="s-title">{title}</h2></Reveal>
      </motion.div>
      {lede && <Reveal delay={0.12} as="p" className="s-lede">{lede}</Reveal>}
    </header>
  );
}

/** Frosted glass panel with a rim of light. */
export function Panel({ children, className = '', delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  return (
    <Reveal delay={delay} className={`panel ${className}`}>
      <span className="panel__rim" aria-hidden="true" />
      {children}
    </Reveal>
  );
}

/** Number that counts up the first time it is seen. */
export function Count({ to, format, duration = 1.6 }: { to: number; format: (v: number) => string; duration?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const seen = useInView(ref, { once: true, margin: '-10% 0px' });
  const reduced = useReducedMotion();
  const [v, setV] = useState(reduced ? to : 0);
  useEffect(() => {
    if (!seen || reduced) return;
    const c = animate(0, to, { duration, ease, onUpdate: setV });
    return () => c.stop();
  }, [seen, reduced, to, duration]);
  return <span ref={ref} className="num">{format(reduced ? to : v)}</span>;
}

/** Words light up one by one as the paragraph scrolls through the viewport. */
export function ScrollWords({ text, className }: { text: string; className?: string }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start 0.85', 'end 0.45'] });
  const words = text.split(' ');
  return (
    <p ref={ref} className={className}>
      {words.map((w, i) => (
        <Word key={i} p={scrollYProgress} from={i / words.length} to={(i + 1) / words.length}>{w}</Word>
      ))}
    </p>
  );
}
function Word({ children, p, from, to }: { children: string; p: MotionValue<number>; from: number; to: number }) {
  const opacity = useTransform(p, [from, to], [0.16, 1]);
  const accent = children.startsWith('*');
  return (
    <motion.span style={{ opacity }} className={accent ? 'w-accent' : undefined}>
      {accent ? children.slice(1) : children}{' '}
    </motion.span>
  );
}
