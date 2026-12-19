import { useEffect } from 'react';
import Lenis from 'lenis';
import { useReducedMotion } from 'motion/react';
import { Hero } from './components/Hero';
import { Nav } from './components/Nav';
import { Particles } from './components/Particles';
import { Backdrop } from './components/Backdrop';
import { CliBanner } from './components/CliBanner';
import { Story } from './components/story/Story';
import './story.css';

export default function App() {
  const reduced = useReducedMotion();

  // Inertial scrolling, with in-page links eased into place.
  useEffect(() => {
    if (reduced) return;
    const lenis = new Lenis({ lerp: 0.09, smoothWheel: true, anchors: { offset: -24 } });
    let raf = 0;
    const loop = (t: number) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); lenis.destroy(); };
  }, [reduced]);

  return (
    <>
      <Backdrop />
      <Particles />
      <Nav />
      <Hero />
      <CliBanner />
      <Story />
    </>
  );
}
