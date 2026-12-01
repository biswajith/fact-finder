import type { MatrixView } from '../api/types';
import page from '../ui/Page.module.css';
import styles from './MatrixPage.module.css';

/** The proposal's parts as the buyer prescribes them: limits, and the criteria that score each. */
export function OutlinePanel({ view }: { view: MatrixView }) {
  const rows = new Map<string, number>();
  for (const r of view.rows) for (const t of r.place.targets) rows.set(t, (rows.get(t) ?? 0) + 1);
  if (!view.parts.length) return <div className={page.empty}>The buyer&apos;s documents prescribe no outline for the proposal.</div>;
  return (
    <div className={styles.panel}>
      <div role="table" aria-label="Proposal outline">
        <div className={`${styles.partRow} ${styles.head}`} role="row">
          <div role="columnheader">Part</div><div role="columnheader">Title</div><div role="columnheader">Limit</div>
          <div role="columnheader">Scored under</div><div role="columnheader">Rows</div>
        </div>
        {view.parts.map((p) => (
          <div key={p.key} className={styles.partRow} role="row">
            <div role="cell">{p.key}</div>
            <div role="cell">{p.title}{p.problems.map((x) => <div key={x} className={styles.problem}>{x}</div>)}</div>
            <div role="cell">{p.limit || '–'}</div>
            <div role="cell">{p.criteria.join('; ') || '–'}</div>
            <div role="cell" className={styles.num}>{rows.get(p.key) ?? 0}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
