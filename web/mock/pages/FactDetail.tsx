import { useState } from 'react';
import { ActionButton, Button, TextArea } from '@adobe/react-spectrum';
import Close from '@spectrum-icons/workflow/Close';
import ChevronLeft from '@spectrum-icons/workflow/ChevronLeft';
import { wordDiff } from '../../src/lib/changesView';
import { Chip, LevelChip, StatusChip } from '../ui/Chip';
import { CitationLine } from '../ui/CitationLine';
import { docName, fact, factById, type Fact } from '../durham';
import { Link } from '../router';
import { categoryName, extra } from '../factsView';
import styles from './FactDetail.module.css';


interface Props {
  factId: string;
  /** `panel` is a wide right panel with a close button; `page` fills the main column and has a back link. */
  mode: 'panel' | 'page';
  backTo: string;
  onClose: () => void;
  onAsk: (f: Fact) => void;
  hrefFor: (id: string) => string;
}

export function FactDetail({ factId, mode, backTo, onClose, onAsk, hrefFor }: Props) {
  const f = fact(factId);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const [text, setText] = useState<string | null>(null);
  const [deleted, setDeleted] = useState(false);
  if (!f) {
    return <div className={styles.root}><p className={styles.muted}>No fact {factId}.</p><Link to={backTo}>Back to the facts</Link></div>;
  }
  const x = extra(f);
  const shown = text ?? f.text;
  const links = (x.relations ?? []).filter((r) => !r.rejected);
  const otherEnd = (r: NonNullable<typeof x.relations>[number]) => (r.from.fact_id === f.fact_id ? r.to.fact_id : r.from.fact_id);
  return (
    <article className={`${styles.root} ${mode === 'panel' ? styles.panel : styles.page}`} aria-label="Fact">
      <header className={styles.head}>
        {mode === 'page' ? (
          <Link to={backTo} className={styles.back}><ChevronLeft size="S" />Back to the facts</Link>
        ) : (
          <div className={styles.kicker}>{categoryName(f.category)}</div>
        )}
        {mode === 'panel' && <ActionButton isQuiet aria-label="Close the fact" onPress={onClose}><Close /></ActionButton>}
      </header>
      {mode === 'page' && <div className={styles.kicker}>{categoryName(f.category)}</div>}
      <div className={styles.chips}>
        <LevelChip level={f.level} />
        <StatusChip status={f.status} />
        {f.flags.map((fl) => <Chip key={fl} tone={fl === 'risk' ? 'bad' : fl === 'mandatory' ? 'warn' : 'neutral'}>{fl}</Chip>)}
        {f.edited && <Chip tone="info">Edited</Chip>}
        {deleted && <Chip tone="bad">Deleted</Chip>}
      </div>

      {editing ? (
        <div className={styles.edit}>
          <TextArea label="Fact text" value={draft} onChange={setDraft} width="100%" />
          <div className={styles.row}>
            <Button variant="accent" onPress={() => { setText(draft); setEditing(false); }}>Save</Button>
            <Button variant="secondary" style="outline" onPress={() => setEditing(false)}>Cancel</Button>
          </div>
        </div>
      ) : (
        <>
          <p className={`${styles.text} ${deleted ? styles.gone : ''}`}>{shown}</p>
          {text && <p className={styles.diff}>{wordDiff(f.text, text).map((p, i) => <span key={i} className={styles[p.kind]}>{p.text}</span>)}</p>}
        </>
      )}
      {f.key && (
        <dl className={styles.kv}>
          <dt>Key</dt><dd><code>{f.key}</code></dd>
          {f.value && (<><dt>Value</dt><dd>{f.value}</dd></>)}
        </dl>
      )}
      {f.note && <p className={styles.note}>{f.note}</p>}

      <div className={styles.actions}>
        <Button variant="secondary" isDisabled={deleted} onPress={() => { setDraft(shown); setEditing(true); }}>Edit text</Button>
        {deleted
          ? <Button variant="secondary" onPress={() => setDeleted(false)}>Restore</Button>
          : <Button variant="negative" style="outline" onPress={() => setDeleted(true)}>Delete</Button>}
        <Button variant="primary" style="outline" onPress={() => onAsk(f)}>Ask in chat</Button>
      </div>

      <h3 className={styles.h}>Where it comes from</h3>
      {f.citations.length ? f.citations.map((c) => <CitationLine key={c.id} c={c} />) : <p className={styles.muted}>No citation.</p>}
      <p className={styles.muted}>Read from {docName(f.doc_no)}{x.playbook ? ` (${x.playbook})` : ''}.</p>

      <h3 className={styles.h}>How sure the reading is</h3>
      <p className={styles.muted}>
        {x.agreement ? `${x.agreement} readings agreed on the category.` : 'No readings recorded.'}
        {x.votes && x.votes.length > 0 && <> Votes: {x.votes.join(', ')}.</>}
      </p>

      {links.length > 0 && (
        <>
          <h3 className={styles.h}>Stated elsewhere</h3>
          <ul className={styles.list}>
            {links.map((r) => {
              const other = factById.get(otherEnd(r));
              return (
                <li key={r.id}>
                  <Chip tone="info">{r.kind.toLowerCase()}</Chip>{' '}
                  {other ? <Link to={hrefFor(other.fact_id)}>{other.text}</Link> : <span className={styles.muted}>{otherEnd(r)}</span>}
                  {other && <span className={styles.muted}> ({docName(other.doc_no)})</span>}
                </li>
              );
            })}
          </ul>
        </>
      )}
      {x.conflicts && x.conflicts.length > 0 && (
        <>
          <h3 className={styles.h}>Open conflicts</h3>
          <ul className={styles.list}>{x.conflicts.map((c) => <li key={String(c)}><Link to="/bids/durham/conflicts">{String(c)}</Link></li>)}</ul>
        </>
      )}
    </article>
  );
}
