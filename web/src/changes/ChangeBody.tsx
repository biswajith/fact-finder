import type { Change } from '../api/types';
import { detailsOf, fieldName, fieldValue, wordDiff } from '../lib/changesView';
import styles from './ChangesPage.module.css';

function Field({ field, before, after }: { field: string; before: unknown; after: unknown }) {
  const text = typeof after === 'string' && typeof before === 'string';
  return (
    <p className={styles.diff}>
      <span className={styles.field}>{fieldName(field)}</span>
      {text
        ? wordDiff(before, after).map((p, i) => <span key={i} className={styles[p.kind]}>{p.text}</span>)
        : <>{fieldValue(field, before)} to {fieldValue(field, after)}</>}
    </p>
  );
}

/** What one change did, as a marked-up text, a sentence, or the words of the conflict and the choice. */
export function ChangeBody({ c }: { c: Change }) {
  const d = detailsOf(c);
  switch (c.op) {
    case 'edit': return <>{Object.entries(c.fields).map(([k, after]) => <Field key={k} field={k} before={d.before[k]} after={after} />)}</>;
    case 'add': return <p className={styles.diff}>{typeof c.fields.text === 'string' ? c.fields.text : c.fact_text}</p>;
    case 'delete': return <p className={`${styles.diff} ${styles.removed}`}>{c.fact_text}</p>;
    case 'raise':
    case 'resolve': return <p className={styles.diff}>{d.conflictTitle}{d.choice && <><br /><strong>Chosen: {d.choice}</strong></>}</p>;
    default: return d.description ? <p className={styles.diff}>{d.description}</p> : null;
  }
}
