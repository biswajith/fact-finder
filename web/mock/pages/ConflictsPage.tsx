import { useMemo, useState } from 'react';
import { Button, Item, Picker, TextField } from '@adobe/react-spectrum';
import { conflicts, factById, type Conflict, type ConflictOption } from '../durham';
import { Chip, StatusChip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { Link, href, useRoute } from '../router';
import styles from './ConflictsPage.module.css';

export const ORIGINS: { key: string; label: string; says: string }[] = [
  { key: 'check', label: 'Check', says: 'One document contradicts itself.' },
  { key: 'xref', label: 'Cross-reference', says: 'A document points at something that is not there.' },
  { key: 'relate', label: 'Relation', says: 'A document changes or contradicts another document.' },
  { key: 'ladder', label: 'Level', says: 'Documents of different levels disagree. Both are kept until you choose.' },
  { key: 'pair', label: 'Pair', says: 'Two facts look like the same point but differ.' },
  { key: 'key', label: 'Value', says: 'The buyer gives two values for one thing.' },
  { key: 'consistency', label: 'Consistency', says: 'A change you made disagrees with another fact.' },
  { key: 'raised', label: 'Raised', says: 'Someone raised this in the chat.' },
];

/** What choosing an option does, in words: the server gives the change records, not the sentence. */
export function whatItChanges(o: ConflictOption): string {
  if (o.question) return 'Changes nothing. The conflict stays open as a question for the buyer.';
  if (!o.changes.length) return 'Closes the conflict. Both facts stay as they are.';
  return o.changes.map((c) => {
    const op = String(c.op);
    if (op === 'set_value') return `Sets "${String(c.key)}" to "${String(c.value)}".`;
    if (op === 'edit' && c.add_flag) return `Marks the other fact as ${String(c.add_flag)}. It stays, dimmed, with a link to this one.`;
    if (op === 'edit') return 'Edits the fact.';
    if (op === 'delete') return 'Deletes the fact.';
    return `${op}.`;
  }).join(' ');
}

function Card({ c, picked, onPick, onReopen, focus }: { c: Conflict; picked?: string; onPick: (answer: string) => void; onReopen: () => void; focus: boolean }) {
  const [own, setOwn] = useState('');
  const origin = ORIGINS.find((o) => o.key === c.origin);
  const resolved = c.status !== 'open' || picked !== undefined;
  return (
    <article className={`${styles.card} ${focus ? styles.focus : ''}`} id={c.id} aria-labelledby={`t-${c.id}`}>
      <header className={styles.head}>
        <Chip tone="info">{origin?.label ?? c.origin}</Chip>
        <StatusChip status={resolved ? 'resolved' : 'open'} />
      </header>
      <h2 id={`t-${c.id}`} className={styles.title}>{c.title}</h2>
      <p className={styles.reason}>{c.description || origin?.says}</p>
      <ul className={styles.facts}>
        {c.fact_ids.map((id) => {
          const f = factById.get(id);
          return f ? <li key={id}><Link to={href('/bids/durham/facts', { fact: id })}>{f.text}</Link></li> : null;
        })}
      </ul>
      {resolved ? (
        <p className={styles.done}>Resolved: {picked ?? 'your choice'}. <Button variant="secondary" style="outline" onPress={onReopen}>Reopen</Button></p>
      ) : (
        <>
          <ul className={styles.options}>
            {c.options.map((o, i) => (
              <li key={i} className={styles.option}>
                <div>
                  <div className={styles.label}>{o.label}</div>
                  <div className={styles.effect}>{whatItChanges(o)}</div>
                </div>
                <Button variant={o.question ? 'secondary' : 'primary'} style="outline" onPress={() => onPick(o.label)}>{o.question ? 'Ask' : 'Choose'}</Button>
              </li>
            ))}
          </ul>
          <div className={styles.own}>
            <TextField aria-label="Answer in your own words" value={own} onChange={setOwn} placeholder="Or answer in your own words" width="100%" />
            <Button variant="secondary" isDisabled={!own.trim()} onPress={() => onPick(own.trim())}>Resolve</Button>
          </div>
        </>
      )}
    </article>
  );
}

export function ConflictsPage() {
  const { query } = useRoute();
  const [origin, setOrigin] = useState(ORIGINS.find((o) => o.key === query.get('origin'))?.key ?? 'all');
  const [status, setStatus] = useState('open');
  const [picked, setPicked] = useState<Record<string, string | null>>({});
  const focus = query.get('id') ?? '';
  const counts = useMemo(() => {
    const m: Record<string, number> = {};
    for (const c of conflicts) m[c.origin] = (m[c.origin] ?? 0) + 1;
    return m;
  }, []);
  const isOpen = (c: Conflict) => c.status === 'open' && !(c.id in picked && picked[c.id] !== null);
  const rows = conflicts.filter((c) => (origin === 'all' || c.origin === origin) && (status === 'all' || (status === 'open') === isOpen(c)));
  return (
    <div className={page.page}>
      <PageHead title="Conflicts" sub={`${conflicts.filter(isOpen).length} open. Every place the documents disagree, in one list.`} />
      <div className={styles.tools}>
        <Picker label="Where it came from" selectedKey={origin} onSelectionChange={(k) => setOrigin(String(k))} width="size-3000">
          {[<Item key="all">All origins ({conflicts.length})</Item>, ...ORIGINS.map((o) => <Item key={o.key}>{`${o.label} (${counts[o.key] ?? 0})`}</Item>)]}
        </Picker>
        <Picker label="Status" selectedKey={status} onSelectionChange={(k) => setStatus(String(k))} width="size-2000">
          <Item key="open">Open</Item>
          <Item key="resolved">Resolved</Item>
          <Item key="all">All</Item>
        </Picker>
      </div>
      <div className={styles.list}>
        {rows.map((c) => (
          <Card key={c.id} c={c} focus={focus === c.id} picked={picked[c.id] ?? undefined}
            onPick={(a) => setPicked({ ...picked, [c.id]: a })} onReopen={() => setPicked({ ...picked, [c.id]: null })} />
        ))}
        {rows.length === 0 && <div className={page.empty}>No conflicts match.</div>}
      </div>
    </div>
  );
}
