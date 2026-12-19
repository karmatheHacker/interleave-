import { motion, useReducedMotion, useScroll, useTransform } from 'motion/react';

/**
 * The hero's bougainvillea photo carried behind the whole story: sharp, darkened,
 * and drifting deeper (slow zoom and rise) as the page scrolls.
 */
export function Backdrop() {
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll();
  const scale = useTransform(scrollYProgress, [0, 1], [1.08, 1.32]);
  const y = useTransform(scrollYProgress, [0, 1], ['0%', '-6%']);
  const x = useTransform(scrollYProgress, [0, 0.5, 1], ['0%', '-2%', '1.5%']);

  return (
    <div className="backdrop" aria-hidden="true">
      <motion.picture className="backdrop__photo" style={reduced ? undefined : { scale, x, y }}>
        <source
          type="image/webp"
          srcSet="/assets/img/hero-960.webp 960w, /assets/img/hero-1600.webp 1600w, /assets/img/hero-2400.webp 2400w"
          sizes="100vw"
        />
        <img src="/assets/img/hero-1600.jpg" alt="" decoding="async" loading="lazy" />
      </motion.picture>
      <div className="backdrop__shade" />
    </div>
  );
}
