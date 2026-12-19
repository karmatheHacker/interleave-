import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useMotionValueEvent, useReducedMotion, useScroll } from 'motion/react';
import { ease } from './fmt';

// Frozen development fit from frozen.py: expected = A + B × input characters; flag above CUTOFF.
const A = 6.917623579360926;
const B = 0.003550025383698413;
const CUTOFF = 16.450022943072387;

// One illustrative session. Gaps are seconds before each tool call; chars is the call's input size.
const CALLS = [
  { tool: 'Read', gap: 2.1, chars: 90 },
  { tool: 'Grep', gap: 3.4, chars: 60 },
  { tool: 'Read', gap: 1.6, chars: 110 },
  { tool: 'Edit', gap: 4.2, chars: 520 },
  { tool: 'Bash', gap: 46.3, chars: 180, message: 'use the staging key, not prod' },
  { tool: 'Read', gap: 2.6, chars: 95 },
  { tool: 'Write', gap: 21.0, chars: 4200 },
  { tool: 'Bash', gap: 3.0, chars: 140 },
  { tool: 'Edit', gap: 2.4, chars: 380 },
];

const STEPS = [
  { k: 'An agent works.', t: 'Each mark is a tool call in a coding session: read a file, search, edit, run a command. The log keeps a timestamp for every one.' },
  { k: 'Measure every pause.', t: 'The gap is the time from the previous call or result to the next call. Alone, an agent moves on in seconds.' },
  { k: 'Subtract the writing time.', t: 'A long edit takes longer to write. The frozen fit expects 6.9 s plus 3.6 ms per character of input, so the slow Write is explained away.' },
  { k: 'What is left is a person.', t: 'Only one pause still runs past the 16.45 s cutoff: someone read the output and typed a message. That interval is flagged to check against delivery records.' },
];

function useNarrow() {
  const q = '(max-width: 700px)';
  const [narrow, setNarrow] = useState(() => window.matchMedia(q).matches);
  useEffect(() => {
    const m = window.matchMedia(q);
    const on = () => setNarrow(m.matches);
    m.addEventListener('change', on);
    return () => m.removeEventListener('change', on);
  }, []);
  return narrow;
}

export function GapScroller() {
  const narrow = useNarrow();
  const calls = narrow ? CALLS.filter((_, i) => [0, 1, 3, 4, 6, 7].includes(i)) : CALLS;
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] });
  const [p, setP] = useState(reduced ? 1 : 0);
  useMotionValueEvent(scrollYProgress, 'change', (v) => setP(v));

  const step = Math.min(3, Math.floor(p * 4.2));
  const within = (s: number) => Math.min(1, Math.max(0, p * 4.2 - s));

  const W = narrow ? 460 : 880, H = 380, base = 250, left = narrow ? 8 : 40, right = narrow ? 8 : 40;
  const max = 56;
  const yv = (v: number) => base - (v / max) * 220;
  const slot = (W - left - right) / calls.length;

  return (
    <section ref={ref} className="scroller" aria-label="How Interleave scores a pause">
      <div className="scroller__stick">
        <div className="scroller__copy">
          <h2 className="s-title s-title--sm">A pause is not a person.<br />But it is a clue.</h2>
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li key={i} data-n={i + 1} className={i === step ? 'is-on' : i < step ? 'is-done' : ''}>
                <b>{s.k}</b>
                <AnimatePresence initial={false}>
                  {i === step && (
                    <motion.span
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      transition={{ duration: 0.45, ease }}
                    >
                      {s.t}
                    </motion.span>
                  )}
                </AnimatePresence>
              </li>
            ))}
          </ol>
        </div>

        <div className="scroller__stage panel">
          <span className="panel__rim" aria-hidden="true" />
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Illustrative session: nine tool calls, one long pause with a human message">
            <defs>
              <linearGradient id="bar-msg" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor="#f2a3b4" />
                <stop offset="1" stopColor="#ad3457" />
              </linearGradient>
              <linearGradient id="bar-agent" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor="#efe2d4" stopOpacity="0.9" />
                <stop offset="1" stopColor="#9a857d" stopOpacity="0.7" />
              </linearGradient>
            </defs>
            <line x1={left} x2={W - right} y1={base} y2={base} className="sc-axis" />
            {/* cutoff */}
            <motion.g animate={{ opacity: step >= 3 ? 1 : 0 }} transition={{ duration: 0.6 }}>
              <line x1={left} x2={W - right} y1={yv(CUTOFF)} y2={yv(CUTOFF)} className="sc-cut" />
              <text x={W - right} y={yv(CUTOFF) - 8} textAnchor="end" className="sc-note">16.45 s cutoff</text>
            </motion.g>
            {calls.map((c, i) => {
              const cx = left + slot * (i + 0.5);
              const shown = within(0) * calls.length > i ? 1 : 0;
              const expected = A + B * c.chars;
              const residual = c.gap - expected;
              const gapH = step >= 1 ? Math.min(c.gap, max) * within(1) : 0;
              const sub = step >= 2 ? expected * within(2) : 0;
              const resid = step >= 2 ? c.gap - sub : gapH;
              const flagged = step >= 3 && residual > CUTOFF;
              const top = yv(Math.max(0, resid));
              const dip = Math.max(0, -resid) * (220 / max);
              const bw = Math.min(46, slot * 0.5);
              return (
                <g key={i} style={{ opacity: shown, transition: 'opacity .4s' }}>
                  {/* expected writing time, shown as a ghost once subtracted */}
                  {step >= 2 && (
                    <rect x={cx - bw / 2} y={yv(Math.min(c.gap, max))} width={bw} height={base - yv(Math.min(c.gap, max))} rx={6} className="sc-ghost" />
                  )}
                  {dip > 0 && <rect x={cx - bw / 2} y={base} width={bw} height={dip} rx={5} className="sc-dip" />}
                  <rect
                    x={cx - bw / 2}
                    y={top}
                    width={bw}
                    height={Math.max(0, base - top)}
                    rx={6}
                    fill={c.message && step >= 3 ? 'url(#bar-msg)' : 'url(#bar-agent)'}
                    className={flagged ? 'sc-bar is-flag' : 'sc-bar'}
                  />
                  {step >= 1 && (
                    <text x={cx} y={top - 10} textAnchor="middle" className={flagged ? 'sc-val is-flag' : 'sc-val'}>
                      {(step >= 2 ? resid : c.gap * within(1)).toFixed(1).replace('-', '−')} s
                    </text>
                  )}
                  <circle cx={cx} cy={base + 40} r={7} className="sc-tick" />
                  <text x={cx} y={base + 66} textAnchor="middle" className="sc-tool">{c.tool}</text>
                  {step >= 2 && c.chars > 1000 && (
                    <text x={cx} y={base + 86} textAnchor="middle" className="sc-sub">{c.chars.toLocaleString()} chars</text>
                  )}
                  {flagged && c.message && (
                    <motion.g initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease }}>
                      <rect x={Math.max(4, Math.min(W - 304, cx - 150))} y={top - 86} width={300} height={44} rx={22} className="sc-bubble" />
                      <text x={Math.max(154, Math.min(W - 154, cx))} y={top - 58} textAnchor="middle" className="sc-bubble-t">“{c.message}”</text>
                    </motion.g>
                  )}
                </g>
              );
            })}
          </svg>
          <p className="note">Illustrative session. The coefficients and cutoff are the project's frozen development values.</p>
        </div>
      </div>
    </section>
  );
}
