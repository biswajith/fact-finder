import { useState } from 'react';
import { Button } from '@adobe/react-spectrum';
import ChevronLeft from '@spectrum-icons/workflow/ChevronLeft';
import { Link } from 'react-router';
import { useCategoryNames } from '../api/queries';
import { useDeleteFact, useFact, useFactDocuments, usePatchFact, useRestoreFact } from '../api/factQueries';
import type { Fact } from '../api/types';
import { replacedState } from '../lib/factExtras';
import { wordDiff } from '../lib/changesView';
import { patchOf, type FactFormValues } from '../lib/factPatch';
import { categoryName } from '../lib/factsView';
import { Chip, FlagChips, LevelChip, StatusChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import styles from './FactDetail.module.css';
import { FactForm } from './FactForm';
import { Elsewhere, OpenConflicts, Reading, Sources } from './FactSections';

interface Props {
  bid: string; factId: string; backTo: string;
  onAsk: (f: Fact) => void; hrefFor: (id: string) => string; labels: Map<number, string>;
}

function Replaced({ fact, hrefFor }: { fact: Fact; hrefFor: (id: string) => string }) {
  const state = replacedState(fact);
  if (!state) return null;
  if (state.kind === 'by') return <div className={styles.alert}>Replaced by a later document: <Link to={hrefFor(state.id)}>see the fact that replaces it</Link>.</div>;
  return <div className={styles.alert}>{state.kind === 'removed' ? 'Removed by a later document.' : 'Replaced by a later document.'}</div>;
}

function Alerts({ fact, hrefFor }: { fact: Fact; hrefFor: (id: string) => string }) {
  const problems = fact.problems ?? [];
  const stale = fact.stale ?? '';
  const decided = fact.resolution?.text ?? '';
  return (
    <>
      <Replaced fact={fact} hrefFor={hrefFor} />
      {stale && <div className={styles.alert}>Check: {stale}</div>}
      {problems.length > 0 && <div className={styles.alert}><strong>Needs review</strong><ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul></div>}
      {decided && <div className={styles.alert}>You decided: {decided}</div>}
    </>
  );
}

function Actions({ bid, fact, onEdit, onAsk }: { bid: string; fact: Fact; onEdit: () => void; onAsk: () => void }) {
  const del = useDeleteFact(bid);
  const restore = useRestoreFact(bid);
  const busy = del.isPending || restore.isPending;
  const error = del.error ?? restore.error;
  return (
    <>
      <div className={styles.actions}>
        <Button variant="secondary" isDisabled={fact.deleted} onPress={onEdit}>Edit</Button>
        {fact.deleted || (fact.edited && fact.origin === 'extracted')
          ? <Button variant="secondary" isDisabled={busy} onPress={() => restore.mutate(fact.fact_id)}>{fact.deleted ? 'Restore' : 'Restore the extracted text'}</Button>
          : null}
        {!fact.deleted && <Button variant="negative" style="outline" isDisabled={busy} onPress={() => del.mutate({ factId: fact.fact_id })}>Delete</Button>}
        <Button variant="primary" style="outline" onPress={onAsk}>Ask in chat</Button>
      </div>
      {error && <InlineError title="The change was not saved" error={error} />}
    </>
  );
}

/** The key's current value, when it is no longer the one this fact states: the fact stays as a record of what its source
 * said, and the value that holds now is shown with it (DECISIONS 8.3). */
function ValueNow({ bid, fact, now }: { bid: string; fact: Fact; now: NonNullable<Fact['value_now']> }) {
  return (
    <div className={styles.now} role="note" aria-label="Current value">
      <span className={styles.nowValue}>Now {now.value}</span> <StatusChip status={now.status} />
      <p className={styles.nowWhy}>
        This fact records {fact.value ?? 'an earlier value'}, as its source says; the value that holds now is {now.value}.{' '}
        <Link to={`/bids/${bid}/values?q=${encodeURIComponent(now.key)}`}>See it on the Values page</Link>
      </p>
    </div>
  );
}

/** The fact's key and the value it states, and the value that holds now when that is another. */
function KeyValue({ bid, fact }: { bid: string; fact: Fact }) {
  if (!fact.key) return null;
  return (
    <>
      {fact.value_now && <ValueNow bid={bid} fact={fact} now={fact.value_now} />}
      <dl className={styles.kv}>
        <dt>Key</dt><dd><code>{fact.key}</code></dd>
        {fact.value && <><dt>{fact.value_now ? 'It states' : 'Value'}</dt><dd>{fact.value}</dd></>}
      </dl>
    </>
  );
}

function Text({ bid, fact }: { bid: string; fact: Fact }) {
  const before = fact.original?.text ?? undefined;
  return (
    <>
      <p className={`${styles.text} ${fact.deleted ? styles.gone : ''}`}>{fact.text}</p>
      {fact.edited && before !== undefined && before !== fact.text && (
        <p className={styles.diff}>
          <span className={styles.diffHead}>Changed from the first reading</span>
          {wordDiff(before, fact.text).map((p, i) => <span key={i} className={styles[p.kind]}>{p.text}</span>)}
        </p>
      )}
      <KeyValue bid={bid} fact={fact} />
      {fact.note && <p className={styles.note}>{fact.note}</p>}
    </>
  );
}

function Body({ bid, fact, props }: { bid: string; fact: Fact; props: Props }) {
  const [editing, setEditing] = useState(false);
  const patch = usePatchFact(bid);
  const documents = useFactDocuments(bid).data ?? [];
  const pdfs = new Set(documents.filter((d) => d.has_pdf).map((d) => d.no));
  const ctx = { bid, fact, labels: props.labels, pdfs, hrefFor: props.hrefFor };
  const save = (v: FactFormValues) => {
    const p = patchOf(fact, v);
    if (!Object.keys(p).length) return setEditing(false);
    patch.mutate({ factId: fact.fact_id, patch: p }, { onSuccess: () => setEditing(false) });
  };
  return (
    <>
      <div className={styles.chips}>
        <LevelChip level={fact.level} />
        <StatusChip status={fact.status} />
        <FlagChips flags={fact.flags} />
        {fact.edited && <Chip tone="info">Edited</Chip>}
        {fact.deleted && <Chip tone="bad">Deleted</Chip>}
      </div>
      {editing ? (
        <>
          {patch.isError && <InlineError title="The change was not saved" error={patch.error} />}
          <FactForm fact={fact} busy={patch.isPending} onSubmit={save} onCancel={() => setEditing(false)} />
        </>
      ) : (
        <><Text bid={bid} fact={fact} /><Alerts fact={fact} hrefFor={props.hrefFor} /><Actions bid={bid} fact={fact} onEdit={() => setEditing(true)} onAsk={() => props.onAsk(fact)} /></>
      )}
      <Sources {...ctx} />
      <Reading fact={fact} />
      <Elsewhere {...ctx} />
      <OpenConflicts bid={bid} fact={fact} />
    </>
  );
}

/** One fact in the main column: what it says and where, how sure the reading is, what states it elsewhere, and edit, delete, restore. */
export function FactDetail(props: Props) {
  const { bid, factId, backTo } = props;
  const q = useFact(bid, factId);
  const names = useCategoryNames();
  return (
    <article className={styles.root} aria-label="Fact">
      <header className={styles.head}>
        <Link to={backTo} className={styles.back}><ChevronLeft size="S" />Back to the facts</Link>
      </header>
      {q.isPending && <p className={styles.muted}>Loading the fact...</p>}
      {q.isError && <InlineError title={`Fact ${factId} could not be opened`} error={q.error} />}
      {q.data && <><div className={styles.kicker}>{categoryName(names, q.data.category)}</div><Body key={q.data.fact_id} bid={bid} fact={q.data} props={props} /></>}
    </article>
  );
}

