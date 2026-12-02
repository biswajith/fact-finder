import type { Change } from '../api/types';
import { type ChangeDetails, detailsOf, fieldName, fieldValue, wordDiff } from '../lib/changesView';
import { Chip } from '../ui/Chip';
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

/** An added fact: its words, its category and the page it cites. */
function Added({ c, page }: { c: Change; page: string }) {
  const category = c.fields.category;
  return (
    <>
      <p className={styles.diff}>{typeof c.fields.text === 'string' ? c.fields.text : c.fact_text}</p>
      <div className={styles.tags}>
        {typeof category === 'string' && <Chip>{fieldValue('category', category)}</Chip>}
        {page && <Chip>Page {page}</Chip>}
      </div>
    </>
  );
}

/** A choice on a conflict: the conflict, what was chosen, and what that changed. */
function Choice({ d }: { d: ChangeDetails }) {
  return (
    <div className={styles.diff}>
      {d.conflictTitle}
      {d.choice && <><br /><strong>Chosen: {d.choice}</strong></>}
      {d.effects.length > 0 && <ul className={styles.effects} aria-label="What it changed">{d.effects.map((x, i) => <li key={i}>{x}</li>)}</ul>}
    </div>
  );
}

/** What one change did, as a marked-up text, a sentence, or the words of the conflict and the choice. */
export function ChangeBody({ c }: { c: Change }) {
  const d = detailsOf(c);
  switch (c.op) {
    case 'edit': return <>{Object.entries(c.fields).map(([k, after]) => <Field key={k} field={k} before={d.before[k]} after={after} />)}</>;
    case 'add': return <Added c={c} page={d.page} />;
    case 'delete': return <p className={`${styles.diff} ${styles.removed}`}>{c.fact_text}</p>;
    case 'raise': return <p className={styles.diff}>{d.conflictTitle}</p>;
    case 'resolve': return <Choice d={d} />;
    default: return d.description ? <p className={styles.diff}>{d.description}</p> : null;
  }
}
