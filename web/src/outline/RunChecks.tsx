// The checks of a run as four lanes: a card per check that moves from Found to Fixing to Fixed, or to For you. A card opens the steps of
// its check in one panel under the lanes.
import { useState } from 'react';
import { BEAT_NAME, lastBeat, type BuildFinding } from '../lib/outlineBuild';
import { LANES, lanesOf } from '../lib/outlineRun';
import { Say, Spin } from './Beats';
import styles from './runview.module.css';

const PANEL = 'check-steps';

function Card({ f, on, pick }: { f: BuildFinding; on: boolean; pick: () => void }) {
  const b = lastBeat(f);
  return (
    <li className={styles.card} data-on={on || undefined}>
      <button type="button" className={styles.cardBtn} aria-expanded={on} aria-controls={on ? PANEL : undefined} aria-label={`${on ? 'Hide' : 'Show'} the steps of this check: ${b.text}`} onClick={pick}>
        <span className={styles.cardText}>{f.state === 'open' && <Spin />}{b.text}</span>
      </button>
    </li>
  );
}

/** The opened check told in full, one step per line. */
function Steps({ f, close }: { f: BuildFinding; close: () => void }) {
  const going = f.state === 'open';
  return (
    <section id={PANEL} className={styles.panel} aria-label="Steps of the check">
      <div className={styles.panelHead}><b>{f.text}</b><button type="button" className={styles.close} aria-label="Close the steps" onClick={close}>×</button></div>
      <ol>
        {f.beats.map((x, i) => (
          <li key={i}><span className={styles.stepName}>{going && i === f.beats.length - 1 && <Spin />}{BEAT_NAME[x.stage]}</span><span><Say text={x.text} /></span></li>
        ))}
      </ol>
    </section>
  );
}

export function CheckLanes({ findings }: { findings: BuildFinding[] }) {
  const [picked, setPicked] = useState<string | null>(null);
  const lanes = lanesOf(findings);
  const shown = findings.find((f) => f.id === picked);
  return (
    <div className={styles.checks}>
      <div className={styles.lanes} role="group" aria-label="Checks">
        {LANES.map((l) => (
          <section key={l.id} className={styles.lane} data-lane={l.id} aria-label={l.name}>
            <h4>{l.name}<span>{lanes[l.id].length}</span></h4>
            {lanes[l.id].length === 0
              ? <p className={styles.none} aria-hidden="true">–</p>
              : <ul>{lanes[l.id].map((f) => <Card key={f.id} f={f} on={f.id === picked} pick={() => setPicked(f.id === picked ? null : f.id)} />)}</ul>}
          </section>
        ))}
      </div>
      {shown && <Steps f={shown} close={() => setPicked(null)} />}
    </div>
  );
}
