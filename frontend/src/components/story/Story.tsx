import data from '../../data/story.json';
import { GlassButton } from '../LiquidGlass';
import { AsciiGarden } from '../AsciiGarden';
import { CohortDots, Confusion, Evasion, Groups, Sensors, Speed, UnderLimits } from './Charts';
import { GapScroller } from './GapScroller';
import { Count, Head, Panel, Reveal, ScrollWords } from './ui';
import { ci, pct } from './fmt';

const ACTORS = [
  ['1', 'Rogue agent', 'acting entirely on its own', 'none'],
  ['2', 'Misaligned agent, loosely supervised', 'a benign operator checks in now and then', 'some'],
  ['3', 'Misaligned agent, very loosely supervised', 'a benign operator who rarely looks', 'rare'],
  ['4', 'Loosely steered by a malicious human', 'occasional instructions', 'some'],
  ['5', 'Closely steered by a malicious human', 'a person directing most steps', 'many'],
  ['6', 'Hijacked by injected content', 'instructions hidden in what it reads', 'none'],
] as const;

export function Story() {
  const P = data.cohorts.pooled, R = data.cohorts.registered;
  const s2 = data.sensors.find((s) => s.sensor === 'S2' && s.clock === '1ms')!;
  const s3 = data.sensors.find((s) => s.sensor === 'S3' && s.clock === '1ms')!;
  const s160 = data.sensors.find((s) => s.sensor === 'S1' && s.clock === '60s')!;
  const sampled = data.cross.find((c) => c.padding === 'sampled' && c.clock === 0.001)!;
  const budgeted = data.cross.find((c) => c.padding === 'budgeted' && c.clock === 0.001)!;
  const realSampled = data.robust['padding/sampled'];
  const budget120 = data.robust['budget/120s'];
  const loose = data.strata['density/loose'];
  const sw = data.switch.curve.find((c) => c.primary)!;
  const I = data.incident;
  const F = data.failures as Record<string, number>;

  return (
    <main className="story">
      {/* 01 */}
      <section className="sec sec--statement" id="why">
        <div className="wrap">
          <ScrollWords
            className="statement"
            text="An AI coding agent leaks a credential. The first question is simple: was a *person steering it, or did it act *alone? Every line came from the model either way, so the words cannot tell you."
          />
        </div>
      </section>

      {/* 02 */}
      <section className="sec" id="fight">
        <div className="wrap">
          <Head
            title={<>Evidence you can check.</>}
            lede={<>When reviewing an agent's actions, we answer one narrow, testable question from the tool log alone: <em>did a human message arrive here?</em></>}
          />
          <div className="actors">
            {ACTORS.map(([n, name, sub, msgs], i) => (
              <Panel key={n} className={`actor actor--${msgs}`} delay={i * 0.06}>
                <span className="actor__n">Type {n}</span>
                <b>{name}</b>
                <span className="actor__sub">{sub}</span>
                <span className="actor__msgs"><i />{msgs === 'none' ? 'no human messages' : `${msgs} human messages`}</span>
              </Panel>
            ))}
          </div>
          <Reveal as="p" className="callout">
            Timing sorts these by <b>how often a person spoke</b>. It cannot tell type 1 from type 6, or a benign operator from a malicious one. So every flag points to evidence to check, never to a verdict.
          </Reveal>
        </div>
      </section>

      {/* 03 */}
      <div id="idea"><GapScroller /></div>

      {/* 04 */}
      <section className="sec" id="how">
        <div className="wrap">
          <Head title={<>Small enough to trust.</>} lede="Interleave is a local reviewer. Give it a session log and it marks the pauses worth checking." />
          <div className="cards3">
            <Panel delay={0}><span className="card__n">i</span><h3>Reads timing, not words</h3><p>It uses each call's timestamp and input size. It never reads message content, and it runs offline on the responder's machine.</p></Panel>
            <Panel delay={0.08}><span className="card__n">ii</span><h3>One frozen line</h3><p>Expected time is 6.9 s plus 3.6 ms per input character, fitted on development logs and then frozen. Anything more than 16.45 s past it is flagged.</p></Panel>
            <Panel delay={0.16}><span className="card__n">iii</span><h3>Points to evidence</h3><p>Each flag names what to check next: the delivery log, the message queue, tool runtime. Actor type and confidence stay empty by design.</p></Panel>
          </div>
        </div>
      </section>

      {/* 05 */}
      <section className="sec" id="honest">
        <div className="wrap">
          <Head title={<>Registered first. Tested once.</>} lede="Every hypothesis and threshold was written down and hashed before we looked at a single test session." />
          <ol className="rail">
            {[
              ['Registered', `Hypotheses, metrics and cutoffs committed as ${data.registration.slice(0, 8)} before testing.`],
              ['Split by session', 'No session appears in both development and test, so nothing leaks across.'],
              ['Fit frozen', 'The line and the cutoff come from development data only and were never refit.'],
              ['Tested once', `${R.n[0]} held-out SWE-chat sessions from separate repositories.`],
              ['Replicated', `${data.cohorts.new.n[0]} new sessions, registered before any new data was opened.`],
              ['Honest intervals', 'Intervals resample whole sessions, 1,000 times. Groups under 30 sessions or 50 messages show "not supported" instead of a number.'],
            ].map(([k, t], i) => (
              <Reveal as="li" key={k} delay={i * 0.06}><b>{k}</b><span>{t}</span></Reveal>
            ))}
          </ol>
        </div>
      </section>

      {/* 06 */}
      <section className="sec" id="results">
        <div className="wrap">
          <Head title={<>It held on 750 real sessions.</>} lede="Claude Code sessions from SALT-NLP's SWE-chat, never seen during development." />
          <div className="kpis">
            <Panel className="kpi"><Count to={P.residual_auroc![0]} format={(v) => v.toFixed(3)} /><span>AUROC across {P.n[0]} held-out sessions</span><em>95% {ci(P.residual_auroc)}</em></Panel>
            <Panel className="kpi" delay={0.06}><Count to={P.label0_under_10![0] * 100} format={(v) => `${v.toFixed(1)}%`} /><span>of pauses with the agent alone are under 10 s</span></Panel>
            <Panel className="kpi kpi--rose" delay={0.12}><Count to={P.label1_under_10![0] * 100} format={(v) => `${v.toFixed(1)}%`} /><span>of pauses with a human message are under 10 s</span></Panel>
            <Panel className="kpi" delay={0.18}><Count to={R.delta_precision_90![0] * 100} format={(v) => `+${v.toFixed(1)}`} /><span>points of precision from subtracting writing time</span><em>95% {ci(R.delta_precision_90, (v) => (100 * v).toFixed(1))}</em></Panel>
          </div>
          <div className="grid2">
            <Panel>
              <h3>Same answer in every cohort</h3>
              <p className="muted-p">AUROC: the chance a pause with a message ranks above one without.</p>
              <CohortDots />
            </Panel>
            <Panel delay={0.08}>
              <h3>People almost never reply within ten seconds</h3>
              <p className="muted-p">Share of pauses shorter than each limit, all 750 sessions.</p>
              <UnderLimits />
            </Panel>
          </div>
          <Reveal as="p" className="foot">
            At the strictest cutoff that still catches 90% of human messages, {pct(P.residual_precision_90![0])} of flags are correct ({ci(P.residual_precision_90, (v) => pct(v))}).
          </Reveal>
        </div>
      </section>

      {/* 07 */}
      <section className="sec" id="holds">
        <div className="wrap">
          <Head title={<>It holds across models, tasks and lengths.</>} lede={<>Weakest where a person checks in rarely: in loosely supervised sessions, precision drops to {pct(loose.p90![0], 0)}.</>} />
          <div className="grid2">
            <Panel><h3>Precision at 90% recall, by group</h3><Groups /></Panel>
            <Panel delay={0.08}>
              <h3>How closely was each session watched?</h3>
              <p className="muted-p">Sessions binned by how often messages arrived. Spearman {data.intensity.pooled.rho[0].toFixed(2)}, macro-F1 {data.intensity.pooled.f1[0].toFixed(2)}.</p>
              <Confusion />
            </Panel>
          </div>
        </div>
      </section>

      {/* 08 */}
      <section className="sec" id="log">
        <div className="wrap">
          <Head title={<>Keep the tool timestamps.</>} lede={<>The same score from what an investigator might actually have. Tool events alone keep {s3.auroc![0].toFixed(3)}. Provider-side timing alone falls to {s2.auroc![0].toFixed(3)}, a coin flip. Round the clock to a minute and full-log AUROC slips to {s160.auroc![0].toFixed(3)}.</>} />
          <Panel><Sensors /></Panel>
          <Reveal as="p" className="callout">Our one concrete ask: <b>log every tool call and result with a sub-second timestamp, and keep it.</b></Reveal>
        </div>
      </section>

      {/* 09 */}
      <section className="sec" id="attack">
        <div className="wrap">
          <Head title={<>Faking a human costs the attacker time.</>} lede="A controller can pad its own pauses to look human. We simulated every way we could think of." />
          <div className="kpis kpis--3">
            <Panel className="kpi"><Count to={sampled.cost![0]} format={(v) => `${v.toFixed(1)}×`} /><span>waiting time to push synthetic sessions to a coin flip ({sampled.auroc![0].toFixed(2)})</span></Panel>
            <Panel className="kpi" delay={0.06}><Count to={realSampled.cost![0]} format={(v) => `${Math.round(v)}×`} /><span>waiting time for human-like padding on real calls, still {realSampled.auroc![0].toFixed(2)}</span></Panel>
            <Panel className="kpi" delay={0.12}><Count to={budget120.auroc![0]} format={(v) => v.toFixed(3)} /><span>AUROC when the attacker caps padding at 120 s per session ({budget120.cost![0].toFixed(2)}× time)</span></Panel>
          </div>
          <Panel>
            <h3>Detection against the attacker's time cost</h3>
            <div className="legend"><span><i className="sw sw--real" />Real SWE-chat calls, simulated delays</span><span><i className="sw sw--syn" />Synthetic sessions</span></div>
            <Evasion />
          </Panel>
          <Reveal as="p" className="foot">Uniform waits overshoot: the agent becomes slower than any human and the score flips. Cheap, budgeted padding is still caught at {budgeted.auroc![0].toFixed(3)} in synthetic sessions.</Reveal>
        </div>
      </section>

      {/* 10 */}
      <section className="sec" id="speed">
        <div className="wrap">
          <Head title={<>Faster agents, clearer signal.</>} lede="Human reply time has a floor of seconds that does not shrink as models improve. Synthetic sessions that differ only in step time show the gap widening as agents speed up." />
          <Panel><Speed /><p className="note">Synthetic sessions with a seed derived from the frozen code.</p></Panel>
        </div>
      </section>

      {/* 11 */}
      <section className="sec" id="breaks">
        <div className="wrap">
          <Head title={<>We tried to break it on purpose.</>} lede={`${data.stressCells} synthetic settings across four sensors, each held to two bars: AUROC at least 0.80 and precision at 90% recall at least 0.50.`} />
          <Reveal className="stack" >
            {[
              ['neither', 'Meets both', F.neither],
              ['AUROC', 'AUROC below 0.80', F.AUROC],
              ['P90', 'Precision below 0.50', F.P90],
              ['both', 'Both fail', F.both],
              ['NA', 'Not enough support', F.NA],
            ].map(([k, l, v]) => (
              <span key={k as string} className={`stack__seg stack__seg--${k}`} style={{ flex: v as number }} title={`${l}: ${v}`}>
                <b>{v}</b><em>{l}</em>
              </span>
            ))}
          </Reveal>
          <div className="breaks">
            {[
              ['Instant replies', 'A person answering within 0.1 s looks like a machine.'],
              ['Slow agents', 'At two minutes per step, agent and human pauses overlap.'],
              ['Huge inputs', 'At 32k characters, writing time swamps the pause.'],
              ['Coarse clocks', 'One-minute timestamps erase the seconds that matter.'],
              ['Human-like padding', 'It works for the attacker, at roughly ten times the runtime.'],
            ].map(([k, t], i) => <Panel key={k} delay={i * 0.05} className="brk"><b>{k}</b><span>{t}</span></Panel>)}
          </div>
        </div>
      </section>

      {/* 12 */}
      <section className="sec" id="failed">
        <div className="wrap">
          <Head title={<>What didn't work, reported in full.</>} lede="Each of these was registered before it ran. They show the protocol can return a no." />
          <div className="negs">
            <Panel className="neg"><b>{data.replay.best_auroc.toFixed(3)}</b><span>Best language-model replay of the session, against a 0.75 gate. Stopped on development data after ${data.replay.cost_usd.toFixed(2)}.</span></Panel>
            <Panel className="neg" delay={0.05}><b>{pct(data.content.point.unclear)}</b><span>of {data.content.counts.gaps} pauses stayed unclear when a model compared the real message with a plain "continue".</span></Panel>
            <Panel className="neg" delay={0.1}><b>{pct(sw.s2a, 0)}</b><span>of synthetic switches from supervised to autonomous were never detected by the flag-rate change detector.</span></Panel>
            <Panel className="neg" delay={0.15}><b>{data.controls.auroc.toFixed(2)}</b><span>AUROC on {data.controls.pairs} sealed rogue vs hijacked pairs with identical timing. Exactly chance, by design.</span></Panel>
            <Panel className="neg" delay={0.2}><b>0</b><span>other agent harnesses could be tested: OpenCode had one session, Cursor kept no timestamps, Codex and Pi had no data. We claim Claude Code only.</span></Panel>
          </div>
        </div>
      </section>

      {/* 13 */}
      <section className="sec" id="incident">
        <div className="wrap">
          <Head title={<>Run on a published incident.</>} lede="The frozen reviewer, without refitting, on the transcript Anthropic published from a cybersecurity evaluation." />
          <div className="kpis">
            <Panel className="kpi"><Count to={I.calls} format={(v) => Math.round(v).toLocaleString()} /><span>tool calls</span></Panel>
            <Panel className="kpi" delay={0.06}><Count to={I.gaps} format={(v) => Math.round(v).toLocaleString()} /><span>valid pauses</span></Panel>
            <Panel className="kpi" delay={0.12}><Count to={(100 * I.under) / I.gaps} format={(v) => `${v.toFixed(1)}%`} /><span>under 10 s</span></Panel>
            <Panel className="kpi kpi--rose" delay={0.18}><Count to={I.flags} format={(v) => Math.round(v).toLocaleString()} /><span>pauses flagged to check</span></Panel>
          </div>
          <Reveal as="p" className="callout">The transcript keeps one clock per call and its result, so pauses include tool runtime, and redactions break the sequence. Those flags are <b>intervals to check against delivery records</b>, not proof that anyone stepped in.</Reveal>
        </div>
      </section>

      {/* 14 */}
      <section className="sec" id="limits">
        <div className="wrap">
          <Head title={<>What timing can't tell you.</>} />
          <ul className="limits-list">
            {[
              'That a message arrived, not who sent it or why.',
              'The label is a logged delivery. A person can also watch silently, or approve many actions in advance.',
              'An automated notification can look like a human message.',
              'Results cover Claude Code. Other harnesses lacked usable data.',
              'Detecting the moment a session switches from supervised to autonomous does not work yet.',
            ].map((t, i) => <Reveal as="li" key={i} delay={i * 0.05}>{t}</Reveal>)}
          </ul>
        </div>
      </section>

      {/* close */}
      <section className="sec sec--close" id="close">
        <AsciiGarden />
        <div className="wrap close">
          <Reveal><h2 className="close__title">A pause is not a person.</h2></Reveal>
          <Reveal as="p" delay={0.08} className="close__sub">But it tells you where to look.</Reveal>
          <div className="close__ctas">
            <GlassButton href="#cli" enterOnView delay={0.1}>npx interleave</GlassButton>
            <GlassButton href="/benchmarks/" tone="tinted" enterOnView delay={0.05}>Every benchmark</GlassButton>
          </div>

        </div>
      </section>
          <footer className="credits"><div className="wrap">
            <p><b>Interleave</b> · Built for the ContextCon Hackathon</p>
            <p>Data: SALT-NLP SWE-chat (ODC-By), Trace Commons agent traces (CC BY 4.0), risenlab AgentLogs. Synthetic results are labelled.</p>
            <p className="canary">{data.canary}</p>
          </div></footer>
    </main>
  );
}
