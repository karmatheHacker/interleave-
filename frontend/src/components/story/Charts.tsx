import { useState } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import data from '../../data/story.json';
import { GlassButton } from '../LiquidGlass';
import { ci, ease, f3, pct } from './fmt';

type Est = number[] | null;
const COHORTS = [
  ['registered', 'Registered', 'tested once, 250 sessions'],
  ['new', 'New cohort', '500 sessions, registered first'],
  ['pooled', 'Pooled', 'all 750'],
] as const;

const grow = (delay = 0) => ({
  initial: { scaleX: 0 },
  whileInView: { scaleX: 1 },
  viewport: { once: true, margin: '-10% 0px' },
  transition: { duration: 1.3, ease, delay },
});

/** Raw gap vs length-adjusted score, AUROC with 95% session intervals. */
export function CohortDots() {
  const lo = 0.975, hi = 0.995;
  const x = (v: number) => `${((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * 100}%`;
  const reduced = useReducedMotion();
  return (
    <div className="dots" role="img" aria-label="AUROC by cohort for the raw gap and the length-adjusted score">
      <div className="dots__axis">
        {[0.975, 0.98, 0.985, 0.99, 0.995].map((v) => <span key={v} style={{ left: x(v) }}>{v.toFixed(3)}</span>)}
      </div>
      {COHORTS.map(([k, name, sub], i) => {
        const c = data.cohorts[k];
        return (
          <div className="dots__row" key={k}>
            <div className="dots__label"><b>{name}</b><span>{sub}</span></div>
            <div className="dots__track">
              {([['gap_auroc', 'raw', c.gap_auroc], ['residual_auroc', 'adj', c.residual_auroc]] as [string, string, Est][]).map(([key, cls, e], j) => e && (
                <motion.div
                  key={key}
                  className={`dots__est dots__est--${cls}`}
                  initial={reduced ? false : { opacity: 0, x: -40 }}
                  whileInView={{ opacity: 1, x: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 1, ease, delay: 0.15 * i + 0.1 * j }}
                  title={`${cls === 'adj' ? 'Length-adjusted' : 'Raw gap'}: ${f3(e[0])} (95% ${ci(e)})`}
                >
                  <span className="dots__ci" style={{ left: x(e[1]), width: `calc(${x(e[2])} - ${x(e[1])})` }} />
                  <span className="dots__pt" style={{ left: x(e[0]) }}><em>{e[0].toFixed(3)}</em></span>
                </motion.div>
              ))}
            </div>
          </div>
        );
      })}
      <div className="legend"><span><i className="sw sw--adj" />Length-adjusted score</span><span><i className="sw sw--raw" />Raw gap</span><span className="legend__note">Lines are 95% whole-session intervals</span></div>
    </div>
  );
}

/** Share of gaps under each limit: agent alone vs a message arrived. */
export function UnderLimits() {
  const c = data.cohorts.pooled;
  const rows = [5, 10, 15, 20] as const;
  return (
    <div className="limits">
      {rows.map((s, i) => {
        const a = (c as Record<string, Est>)[`label0_under_${s}`]!;
        const m = (c as Record<string, Est>)[`label1_under_${s}`]!;
        return (
          <div className="limits__row" key={s}>
            <div className="limits__s">&lt; {s} s</div>
            <div className="limits__bars">
              <div className="bar-line"><motion.span className="bar bar--agent" style={{ width: `${a[0] * 68}%` }} {...grow(i * 0.08)} /><b>{pct(a[0])}</b><em>agent alone</em></div>
              <div className="bar-line"><motion.span className="bar bar--msg" style={{ width: `max(4px, ${m[0] * 68}%)` }} {...grow(i * 0.08 + 0.1)} /><b>{pct(m[0])}</b><em>a person messaged</em></div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

const pretty = (k: string) =>
  k.replace('density/', 'Supervision: ').replace('task/', 'Task: ').replace('length/', 'Length: ')
    .replace('model/', 'Model: ').replace('version/', 'Version: ').replace('harness/', 'Harness: ').replace('scenario/A', 'Interactive');

/** Precision at 90% recall by group (pooled cohort). */
export function Groups() {
  const rows = Object.entries(data.strata)
    .filter(([k, g]) => g.p90 && !k.startsWith('harness/') && !k.startsWith('scenario/') && !k.includes('unknown'))
    .sort((a, b) => b[1].p90![0] - a[1].p90![0]);
  return (
    <div className="groups">
      {rows.map(([k, g], i) => {
        const v = g.p90![0];
        const weak = v < 0.6;
        return (
          <div className={`groups__row${weak ? ' is-weak' : ''}`} key={k} title={`${pretty(k)}: ${pct(v)} (95% ${ci(g.p90, (x) => pct(x, 0))}) · ${g.n[0]} sessions`}>
            <span className="groups__k">{pretty(k)}</span>
            <span className="groups__track"><motion.span className="bar" style={{ width: `${v * 100}%` }} {...grow(i * 0.04)} /></span>
            <b className="groups__v">{pct(v, 0)}</b>
          </div>
        );
      })}
    </div>
  );
}

/** Supervision bins: logged rows vs detected columns. */
export function Confusion() {
  const c = data.intensity.pooled;
  const L = ['None', 'Loose', 'Close'];
  const tot = c.conf.flat().reduce((a, b) => a + b, 0);
  const mx = Math.max(...c.conf.flat());
  return (
    <div className="conf">
      <div className="conf__grid">
        <span />
        {L.map((l) => <span key={l} className="conf__h">{l}</span>)}
        {c.conf.map((row, i) => [
          <span key={`r${i}`} className="conf__h conf__h--row">{L[i]}</span>,
          ...row.map((v, j) => (
            <motion.span
              key={`${i}${j}`}
              className={`conf__cell${i === j ? ' is-diag' : ''}`}
              style={{ ['--a' as string]: `${12 + 70 * (v / mx)}%` }}
              initial={{ opacity: 0, scale: 0.85 }}
              whileInView={{ opacity: 1, scale: 1 }}
              viewport={{ once: true }}
              transition={{ duration: 0.7, ease, delay: 0.05 * (i * 3 + j) }}
            >
              <b>{v}</b><em>{pct(v / tot, 0)}</em>
            </motion.span>
          )),
        ])}
      </div>
      <p className="note">Rows: how often a person actually messaged. Columns: what timing alone detected. Diagonal is correct.</p>
    </div>
  );
}

const SENSOR = {
  S1: ['Full session log', 'tool calls, results and input sizes, length-adjusted'],
  S3: ['Tool events only', 'call and result timestamps'],
  S4: ['Public pull-request timeline', 'external events of cloud agents, exploratory'],
  S2: ['Provider-side timing', 'when the model was called, nothing else'],
} as const;

/** Sensor ladder with a clock-resolution switch. */
export function Sensors() {
  const [clock, setClock] = useState('1ms');
  const rows = (['S1', 'S3', 'S4', 'S2'] as const).map((s) =>
    s === 'S4' ? { s, auroc: data.external.auroc as Est } : { s, auroc: (data.sensors.find((x) => x.sensor === s && x.clock === clock)?.auroc ?? null) as Est },
  );
  return (
    <div className="sensors">
      <div className="seg" role="group" aria-label="Clock resolution">
        {[['1ms', '1 ms'], ['1s', '1 s'], ['10s', '10 s'], ['60s', '60 s']].map(([v, l]) => (
          <GlassButton key={v} size="sm" pressed={clock === v} tone={clock === v ? 'tinted' : 'clear'} onClick={() => setClock(v)} enterOnView>{l}</GlassButton>
        ))}
      </div>
      {rows.map(({ s, auroc }) => {
        const v = auroc?.[0] ?? 0.5;
        const w = Math.max(1, ((v - 0.5) / 0.5) * 100);
        return (
          <div className={`sensors__row${v < 0.6 ? ' is-weak' : ''}`} key={s}>
            <div className="sensors__k"><b>{s} · {SENSOR[s][0]}</b><span>{SENSOR[s][1]}</span></div>
            <div className="sensors__track"><motion.span className="bar" animate={{ width: `${w}%` }} initial={false} transition={{ type: 'spring', stiffness: 90, damping: 18 }} /></div>
            <b className="sensors__v">{auroc ? auroc[0].toFixed(3) : 'NA'}</b>
          </div>
        );
      })}
      <p className="note">Bar length runs from a coin flip (0.5) to perfect (1.0). S4 is measured on {data.external.n[0].toLocaleString()} pull requests and keeps its native clock.</p>
    </div>
  );
}

/** Attacker padding: detection vs time cost (log x). */
export function Evasion() {
  const W = 720, H = 340, l = 46, r = 20, t = 16, b = 44;
  const x = (v: number) => l + ((W - l - r) * (Math.log10(v) - Math.log10(0.75))) / (Math.log10(500) - Math.log10(0.75));
  const y = (v: number) => t + (H - t - b) * (1 - v);
  const realName: Record<string, string> = {
    baseline: 'No padding', 'padding/uniform': 'Uniform waits', 'padding/sampled': 'Human-like waits',
    'padding/reading': 'Reading-time waits',
  };
  const real = Object.entries(realName).map(([k, n]) => ({ n, ...data.robust[k as keyof typeof data.robust] })).filter((p) => p.auroc);
  const syn = data.cross.filter((c) => c.clock === 0.001 && c.auroc && c.cost);
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Detection AUROC against the attacker's time multiple">
      {[1, 10, 100].map((v) => (
        <g key={v}><line x1={x(v)} x2={x(v)} y1={t} y2={H - b} className="grid" /><text x={x(v)} y={H - b + 18} textAnchor="middle">{v}×</text></g>
      ))}
      {[0, 0.5, 1].map((v) => (
        <g key={v}><line x1={l} x2={W - r} y1={y(v)} y2={y(v)} className={v === 0.5 ? 'grid grid--mid' : 'grid'} /><text x={l - 8} y={y(v) + 4} textAnchor="end">{v.toFixed(1)}</text></g>
      ))}
      <text x={W - r} y={y(0.5) - 8} textAnchor="end" className="muted">coin flip</text>
      <text x={(W + l) / 2} y={H - 6} textAnchor="middle" className="muted">extra waiting the attacker must add (log scale)</text>
      {syn.map((p, i) => (
        <motion.rect key={`s${i}`} x={x(p.cost![0]) - 7} y={y(p.auroc![0]) - 7} width={14} height={14} rx={3} className="pt pt--syn"
          initial={{ opacity: 0, scale: 0 }} whileInView={{ opacity: 1, scale: 1 }} viewport={{ once: true }} transition={{ delay: 0.3 + i * 0.08, type: 'spring', stiffness: 200, damping: 14 }}>
          <title>{`Synthetic, ${p.padding} padding: AUROC ${f3(p.auroc![0])} at ${p.cost![0].toFixed(2)}× time`}</title>
        </motion.rect>
      ))}
      {real.map((p, i) => (
        <motion.g key={p.n} initial={{ opacity: 0, scale: 0 }} whileInView={{ opacity: 1, scale: 1 }} viewport={{ once: true }}
          transition={{ delay: 0.1 + i * 0.1, type: 'spring', stiffness: 200, damping: 14 }} style={{ transformOrigin: `${x(p.cost?.[0] ?? 1)}px ${y(p.auroc![0])}px` }}>
          <circle cx={x(p.cost?.[0] ?? 1)} cy={y(p.auroc![0])} r={8} className="pt pt--real"><title>{`${p.n} (real SWE-chat calls): AUROC ${f3(p.auroc![0])} at ${(p.cost?.[0] ?? 1).toFixed(2)}× time`}</title></circle>
          <text x={x(p.cost?.[0] ?? 1) + (p.n === 'Uniform waits' ? -12 : 12)} y={y(p.auroc![0]) + (p.n === 'No padding' ? 24 : 4)} textAnchor={p.n === 'Uniform waits' ? 'end' : 'start'} className="pt-label">{p.n}</text>
        </motion.g>
      ))}
    </svg>
  );
}

/** Detection vs agent step time (synthetic). */
export function Speed() {
  const W = 720, H = 300, l = 46, r = 120, t = 16, b = 44;
  const lx = (v: number) => Math.log10(v);
  const x = (v: number) => l + ((W - l - r) * (lx(v) - lx(0.03))) / (lx(200) - lx(0.03));
  const y = (v: number) => t + (H - t - b) * (1 - v);
  const pts = data.speed;
  const path = (k: 'auroc' | 'p90') => pts.map((p, i) => `${i ? 'L' : 'M'}${x(p.step)},${y(p[k][0])}`).join('');
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="AUROC and precision against agent step time">
      {[0.05, 1, 10, 120].map((v) => (
        <g key={v}><line x1={x(v)} x2={x(v)} y1={t} y2={H - b} className="grid" /><text x={x(v)} y={H - b + 18} textAnchor="middle">{v} s</text></g>
      ))}
      {[0, 0.5, 1].map((v) => <g key={v}><line x1={l} x2={W - r} y1={y(v)} y2={y(v)} className="grid" /><text x={l - 8} y={y(v) + 4} textAnchor="end">{v.toFixed(1)}</text></g>)}
      <text x={(W - r + l) / 2} y={H - 6} textAnchor="middle" className="muted">agent's median time per step (log scale)</text>
      {(['auroc', 'p90'] as const).map((k, j) => (
        <g key={k} className={`line line--${k}`}>
          <motion.path d={path(k)} initial={{ pathLength: 0 }} whileInView={{ pathLength: 1 }} viewport={{ once: true }} transition={{ duration: 1.8, ease, delay: j * 0.2 }} />
          {pts.map((p, i) => (
            <motion.circle key={i} cx={x(p.step)} cy={y(p[k][0])} r={6} initial={{ opacity: 0 }} whileInView={{ opacity: 1 }} viewport={{ once: true }} transition={{ delay: 0.4 + i * 0.3 + j * 0.2 }}>
              <title>{`${k === 'auroc' ? 'AUROC' : 'Precision at 90% recall'} at ${p.step} s steps: ${f3(p[k][0])}`}</title>
            </motion.circle>
          ))}
          <text x={x(pts[pts.length - 1].step) + 12} y={y(pts[pts.length - 1][k][0]) + 4}>{k === 'auroc' ? 'AUROC' : 'Precision @ 90% recall'}</text>
        </g>
      ))}
    </svg>
  );
}
