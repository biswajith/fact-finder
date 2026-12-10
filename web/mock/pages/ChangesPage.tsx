import { useState } from 'react';
import { Button } from '@adobe/react-spectrum';
import { wordDiff, fieldName, fieldValue } from '../../src/lib/changesView';
import { changes, type Change } from '../durham';
import { CATEGORY_NAMES } from '../factsView';
import { Chip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { Link, href } from '../router';
import styles from './ChangesPage.module.css';

interface More { before?: Record<string, unknown>; conflict_title?: string; choice?: string; description?: string }

const VERB: Record<string, string> = { edit: 'Edited a fact', delete: 'Deleted a fact', restore: 'Restored a fact', resolve: 'Resolved a conflict', set_value: 'Set a value', add: 'Added a fact' };
const when = (iso: string) => new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const who = (source: string) => (source === 'chat' ? 'The chat' : 'You');

function Body({ c }: { c: Change & More }) {
  if (c.op === 'edit') {
    return (
      <>
        {Object.entries(c.fields).map(([field, after]) => {
          const before = c.before?.[field];
          const text = typeof after === 'string' && typeof before === 'string';
          return (
            <p key={field} className={styles.diff}>
              <span className={styles.field}>{fieldName(field)}</span>
              {text ? wordDiff(before, after).map((p, i) => <span key={i} className={styles[p.kind]}>{p.text}</span>) : <> {fieldValue(field, before, CATEGORY_NAMES)} to {fieldValue(field, after, CATEGORY_NAMES)}</>}
            </p>
          );
        })}
      </>
    );
  }
  if (c.op === 'delete') return <p className={`${styles.diff} ${styles.del}`}>{c.fact_text}</p>;
  if (c.op === 'resolve') return <p className={styles.diff}>{c.conflict_title}<br /><strong>Chosen: {c.choice}</strong></p>;
  if (c.op === 'set_value') return <p className={styles.diff}>{c.description}</p>;
  return null;
}

export function ChangesPage() {
  const [undone, setUndone] = useState<Record<string, boolean>>({});
  return (
    <div className={page.page}>
      <PageHead title="Changes" sub="Everything you and the chat changed on top of what the documents said. Undo puts it back." />
      <ol className={styles.feed}>
        {changes.map((c) => {
          const gone = c.undone || undone[c.id];
          return (
            <li key={c.id} className={`${styles.item} ${gone ? styles.gone : ''}`}>
              <div className={styles.top}>
                <span className={styles.verb}>{VERB[c.op] ?? c.op}</span>
                <span className={styles.who}>{who(c.source)} · {when(c.at)}</span>
                {gone && <Chip>Undone</Chip>}
                <span className={styles.grow} />
                {c.fact_id && <Link to={href('/bids/durham/facts', { fact: c.fact_id })} className={styles.link}>Open the fact</Link>}
                <Button variant="secondary" style="outline" isDisabled={gone} onPress={() => setUndone({ ...undone, [c.id]: true })}>Undo</Button>
              </div>
              <Body c={c as Change & More} />
              {c.reason && <p className={styles.reason}>Why: {c.reason}</p>}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
