import { useEffect, useRef } from 'react';
import { useReducedMotion } from 'motion/react';
import { createCosmos } from '../garden/cosmos';

/** Canvas layer of swaying ASCII cosmos (Anand's garden asset) that reacts to the pointer. */
export function AsciiGarden() {
  const ref = useRef<HTMLCanvasElement>(null);
  const reduced = useReducedMotion() ?? false;

  useEffect(() => {
    if (!ref.current) return;
    return createCosmos(ref.current, { reducedMotion: reduced });
  }, [reduced]);

  return <canvas ref={ref} className="hero__garden" aria-hidden="true" />;
}
