import { Button } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useChanges, useUndo } from '../api/changeQueries';
import type { Change } from '../api/types';
import { canUndo, detailsOf, dueAction, opLabel, whenMade, whoMade } from '../lib/changesView';
import { activeChanges } from '../lib/navView';
import { factsLink } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { Chip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { ChangeBody } from './ChangeBody';
import styles from './ChangesPage.module.css';

/** Who undid a change and when, under it; nothing while it stands. */
function UndoneBy({ c }: { c: Change }) {
  const d = detailsOf(c);
  return d.undoneAt ? <p className={styles.reason}>Undone by {d.undoneBy.toLowerCase()} · {whenMade(d.undoneAt)}</p> : null;
}

/** The button of a row: Undo, or on the due date row the one that takes the other date. */
function Actions({ c, undo }: { c: Change; undo: ReturnType<typeof useUndo> }) {
  const label = dueAction(c) || 'Undo';
  if (!dueAction(c) && !canUndo(c)) return null;
  return <Button variant="secondary" style="outline" isDisabled={undo.isPending} onPress={() => undo.mutate(c.id)} aria-label={dueAction(c) ? undefined : `Undo change ${c.id}`}>{label}</Button>;
}

function ChangeItem({ bid, c }: { bid: string; c: Change }) {
  const undo = useUndo(bid);
  return (
    <li className={`${styles.item} ${c.undone ? styles.gone : ''}`} aria-label={c.source === 'document' || c.op === 'due' ? opLabel(c.op, c.fields, c.source) : `${opLabel(c.op)} ${c.fact_id ?? ''}`}>
      <div className={styles.top}>
        <span className={styles.verb}>{opLabel(c.op, c.fields, c.source)}</span>
        <span className={styles.who}>{whoMade(c.source, c.fields)} · {whenMade(c.at)}</span>
        {c.undone && <Chip>Undone</Chip>}
        <span className={styles.grow} />
        {c.fact_id && <Link to={factsLink(bid, { fact: c.fact_id })} className={styles.link}>Open the fact</Link>}
        <Actions c={c} undo={undo} />
      </div>
      <ChangeBody c={c} />
      {c.reason && <p className={styles.reason}>Why: {c.reason}</p>}
      <UndoneBy c={c} />
      {undo.isError && <InlineError title="The change could not be undone" error={undo.error} />}
    </li>
  );
}

/** Everything changed on top of what the documents said, newest first, each with its words and an Undo. */
export function ChangesPage() {
  const bid = useCurrentBid();
  const q = useChanges(bid.bid_id);
  const list = q.data ?? [];
  const active = activeChanges(list);
  return (
    <div className={page.page}>
      <PageHead title="Changes" sub={list.length ? `${active} in effect${list.length > active ? `, ${list.length - active} undone` : ''}. Undo puts a change back.` : 'Everything you and the chat changed on top of what the documents said.'} />
      {q.isError && <InlineError title="The changes could not be loaded" error={q.error} />}
      {q.data && list.length === 0 && <div className={page.empty}>Nothing has been changed yet.</div>}
      <ol className={styles.feed}>{list.map((c) => <ChangeItem key={c.id} bid={bid.bid_id} c={c} />)}</ol>
    </div>
  );
}
