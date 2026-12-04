import { useState } from 'react';
import { Button, TextField } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useReopen, useResolve } from '../api/conflictQueries';
import type { Conflict } from '../api/types';
import { FactLink } from '../facts/FactLink';
import { answerOf, isOpen, leadOf, originLabel } from '../lib/conflictsView';
import { Chip, StatusChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import styles from './ConflictCard.module.css';

interface Props { bid: string; c: Conflict; labels: Map<number, string>; focus?: boolean; link?: boolean }

function Options({ c, busy, onPick }: { c: Conflict; busy: boolean; onPick: (body: { option: number }) => void }) {
  return (
    <ul className={styles.options}>
      {c.options.map((o, i) => (
        <li key={i} className={styles.option}>
          <div>
            <div className={styles.label}>{o.label}</div>
            {o.text && o.text !== o.label && <blockquote className={styles.quote}>{o.text}</blockquote>}
            <div className={styles.effect}>{o.effect}</div>
          </div>
          <Button variant={o.question ? 'secondary' : 'primary'} style="outline" isDisabled={busy} onPress={() => onPick({ option: i })}>{o.question ? 'Ask' : 'Choose'}</Button>
        </li>
      ))}
    </ul>
  );
}

function OwnAnswer({ busy, onResolve }: { busy: boolean; onResolve: (text: string) => void }) {
  const [own, setOwn] = useState('');
  return (
    <div className={styles.own}>
      <TextField aria-label="Answer in your own words" value={own} onChange={setOwn} placeholder="Or answer in your own words" width="100%" />
      <Button variant="secondary" isDisabled={busy || !own.trim()} onPress={() => onResolve(own.trim())}>Resolve</Button>
    </div>
  );
}

function FactsInvolved({ bid, ids, labels, voices }: { bid: string; ids: string[]; labels: Map<number, string>; voices: Conflict['voices'] }) {
  if (ids.length === 0) return null;
  const said = (id: string) => voices.find((v) => v.fact_id === id)?.said ?? '';
  return (
    <ul className={styles.facts}>
      {ids.map((id) => <li key={id}><FactLink bid={bid} id={id} labels={labels} />{said(id) && <div className={styles.said}>{said(id)}</div>}</li>)}
    </ul>
  );
}

function Footer({ bid, id, error, link }: { bid: string; id: string; error: Error | null; link: boolean }) {
  return (
    <>
      {error && <InlineError title="The answer was not saved" error={error} />}
      {link && <p className={styles.open}><Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(id)}`}>Open in Conflicts</Link></p>}
    </>
  );
}

/** A conflict: why it is one (the server's words), the facts involved, and each option with what choosing it changes. */
export function ConflictCard({ bid, c, labels, focus = false, link = false }: Props) {
  const resolve = useResolve(bid);
  const reopen = useReopen(bid);
  const busy = resolve.isPending || reopen.isPending;
  const open = isOpen(c);
  return (
    <article className={`${styles.card} ${focus ? styles.focus : ''}`} id={c.id} aria-labelledby={`t-${c.id}`}>
      <header className={styles.head}>
        <Chip tone="info" title={c.meaning}>{originLabel(c.origin)}</Chip>
        <StatusChip status={open ? 'open' : 'resolved'} />
      </header>
      <h3 id={`t-${c.id}`} className={styles.title}>{c.title}</h3>
      <p className={styles.reason}>{leadOf(c)}</p>
      <FactsInvolved bid={bid} ids={c.fact_ids} labels={labels} voices={c.voices ?? []} />
      {open ? (
        <>
          <Options c={c} busy={busy} onPick={(body) => resolve.mutate({ id: c.id, body })} />
          <OwnAnswer busy={busy} onResolve={(text) => resolve.mutate({ id: c.id, body: { text } })} />
        </>
      ) : (
        <p className={styles.done}>Resolved: {answerOf(c)}. <Button variant="secondary" style="outline" isDisabled={busy} onPress={() => reopen.mutate(c.id)}>Reopen</Button></p>
      )}
      <Footer bid={bid} id={c.id} error={resolve.error ?? reopen.error} link={link} />
    </article>
  );
}
