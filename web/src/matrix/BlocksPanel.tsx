import { useDecide } from '../api/matrixQueries';
import type { MatrixBlock, MatrixView } from '../api/types';
import { KIND_LABEL } from '../lib/matrixView';
import { InlineError } from '../ui/InlineError';
import styles from './MatrixPage.module.css';
import { PlaceChips, PlaceControls } from './PlacePicker';

function BlockLine({ b, view, bid }: { b: MatrixBlock; view: MatrixView; bid: string }) {
  const decide = useDecide(bid);
  return (
    <div className={`${styles.blockRow} ${b.yields || b.rows ? '' : styles.quiet}`} role="row">
      <div role="cell">
        <div>{b.label}</div>
        {b.problems.map((p) => <div key={p} className={styles.problem}>{p}</div>)}
        {decide.isError && <InlineError title="Not saved" error={decide.error} />}
      </div>
      <div role="cell">{KIND_LABEL[b.kind] ?? b.kind}</div>
      <div role="cell" className={styles.num}>{b.rows || ''}</div>
      <div role="cell">
        {(b.yields || b.place.targets.length > 0) && <PlaceChips view={view} place={b.place} />}
        {b.yields && <PlaceControls view={view} place={b.place} label={b.label} onPlace={(targets) => decide.mutate({ what: 'block', key: b.key, targets })} />}
      </div>
    </div>
  );
}

/** The sections of each buyer document, what kind each is, and where it is answered. One click confirms a whole section. */
export function BlocksPanel({ view, bid }: { view: MatrixView; bid: string }) {
  return (
    <div className={styles.panel}>
      <p className={styles.hint}>Each section of the buyer&apos;s documents, and where the proposal answers it. Its rows follow it unless you place a row yourself.
        Sections of rules, schedule and evaluation make no rows.</p>
      {view.docs.map((d) => (
        <section key={d.no} aria-label={d.label}>
          <h2 className={styles.group}>{d.label} {d.status !== 'read' && <span className={styles.dim}>({d.status})</span>}</h2>
          <div role="table" aria-label={`Sections of ${d.label}`}>
            <div className={`${styles.blockRow} ${styles.head}`} role="row">
              <div role="columnheader">Section</div><div role="columnheader">Kind</div><div role="columnheader">Rows</div><div role="columnheader">Answered in</div>
            </div>
            {view.blocks.filter((b) => b.doc_no === d.no).map((b) => <BlockLine key={b.key} b={b} view={view} bid={bid} />)}
          </div>
        </section>
      ))}
    </div>
  );
}
