// "What I fixed": what the check of the draft found and did while the outline was made, kept with the outline: each fix as what was wrong
// and what was done (with the parts it touched as links), and what was left for the user.
import type { OutlineRepairFinding } from '../api/types';
import { cleanTitle } from '../lib/outlinePageView';
import { Say } from './Beats';
import { useO } from './ctx';
import drafting from './drafting.module.css';
import styles from './outline.module.css';

/** How many fixes a record has and how many things it left for the user. */
export function repairCounts(fs: Pick<OutlineRepairFinding, 'state'>[]): { fixed: number; forYou: number } {
  return { fixed: fs.filter((f) => f.state === 'fixed').length, forYou: fs.filter((f) => f.state !== 'fixed' && f.state !== 'open').length };
}

function PartLinks({ keys }: { keys: string[] }) {
  const { o, go } = useO();
  const named = keys.map((k) => o.parts.find((p) => p.key === k)).filter((p) => p !== undefined);
  if (!named.length) return null;
  return (
    <p className={drafting.recParts}><span className={drafting.recLab}>Parts</span>
      {named.map((p) => <button key={p.key} type="button" className={drafting.textLink} aria-label={`Open ${cleanTitle(p.title)}`} onClick={() => go({ t: 'part', key: p.key })}>{cleanTitle(p.title)}</button>)}
    </p>
  );
}

function Group({ title, count, empty, children }: { title: string; count: number; empty: string; children: React.ReactNode }) {
  return (
    <section className={drafting.sect} aria-label={title}>
      <h3>{title}<span>{count}</span></h3>
      {count === 0 ? <p className={drafting.muted}>{empty}</p> : <ul className={drafting.rec}>{children}</ul>}
    </section>
  );
}

export function FixedView() {
  const { o, go } = useO();
  const all = o.repair.findings;
  const fixed = all.filter((f) => f.state === 'fixed');
  const left = all.filter((f) => f.state !== 'fixed' && f.state !== 'open');
  return (
    <div aria-label="What I did while drafting">
      <h2 className={styles.viewTitle}>What I did while drafting</h2>
      <p className={styles.viewSub}>While I made the outline I checked it and put right what I could. Nothing here changed your instructions.</p>
      <Group title="What I fixed" count={fixed.length} empty="Nothing needed fixing.">
        {fixed.map((f) => (
          <li key={f.id}>
            <p><span className={drafting.recLab}>What was wrong</span><Say text={f.text} /></p>
            <p><span className={drafting.recLab}>What I did</span><Say text={f.did.join('; ')} /></p>
            <PartLinks keys={f.parts} />
          </li>
        ))}
      </Group>
      <Group title="What I left for you" count={left.length} empty="Nothing to answer.">
        {left.map((f) => (
          <li key={f.id}>
            <p><span className={drafting.recLab}>What I saw</span><Say text={f.text} /></p>
            {f.did.length > 0 && <p><span className={drafting.recLab}>What I did</span><Say text={f.did.join('; ')} /></p>}
            <PartLinks keys={f.parts} />
            {(f.state === 'question' || f.state === 'left') && <p><button type="button" className={drafting.textLink} onClick={() => go({ t: 'needs' })}>Answer in Needs you</button></p>}
          </li>
        ))}
      </Group>
    </div>
  );
}
