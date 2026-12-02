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
        : <OldNew before={fieldValue(field, before)} after={fieldValue(field, after)} />}
    </p>
  );
}

/** A value before and after a change: the old one struck out, the new one marked. */
function OldNew({ before, after }: { before: string; after: string }) {
  return <>{before && <><del className={styles.del}>{before}</del>{'\u2192 '}</>}<ins className={styles.ins}>{after}</ins></>;
}

/** A set value: its name, the value it replaced and the new one. */
function SetValue({ c, d }: { c: Change; d: ChangeDetails }) {
  const before = typeof d.before.value === 'string' ? d.before.value : '';
  return (
    <p className={styles.diff}>
      <span className={styles.field}>{d.valueName}</span>
      <OldNew before={before} after={typeof c.fields.value === 'string' ? c.fields.value : ''} />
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
    <>
      <p className={styles.diff}>{d.conflictTitle}{d.choice && <><br /><strong>Chosen: {d.choice}</strong></>}</p>
      {d.effects.length > 0 && (
        <section className={styles.effects} aria-label="What it changed">
          <h3 className={styles.effectsHead}>What it changed</h3>
          <ul>{d.effects.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </section>
      )}
    </>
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
    case 'set_value': return d.valueName ? <SetValue c={c} d={d} /> : <p className={styles.diff}>{d.description}</p>;
    default: return d.description ? <p className={styles.diff}>{d.description}</p> : null;
  }
}
