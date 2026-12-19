import { useState } from 'react';
import { Reveal } from './story/ui';

const COMMAND = 'npx interleave';

export function CliBanner() {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(COMMAND);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      /* ignore clipboard error */
    }
  };

  return (
    <section className="sec sec--cli" id="cli">
      <div className="wrap cli-wrap">
        <Reveal>
          <p className="cli-label">Terminal CLI</p>
          <h2 className="s-title s-title--sm">Run it in your terminal.</h2>
          <p className="s-lede cli-lede">
            Launch from any coding workspace. Authenticate your agent and record every session.
          </p>
        </Reveal>

        <Reveal delay={0.08}>
          <div className="cli-pill" role="group" aria-label="Install and run command">
            <span className="pill__rim" aria-hidden="true" />
            <code className="cli-pill__cmd">
              <span className="cli-pill__prompt" aria-hidden="true">$</span>
              {COMMAND}
            </code>
            <span className="cli-pill__sep" aria-hidden="true" />
            <button
              type="button"
              className={`cli-pill__copy ${copied ? 'is-copied' : ''}`}
              onClick={copy}
              aria-label="Copy npx interleave command"
            >
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
