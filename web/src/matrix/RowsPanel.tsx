import { ActionButton, Item, Picker, SearchField, TextField } from '@adobe/react-spectrum';
import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { useDecide } from '../api/matrixQueries';
import type { MatrixDecision, MatrixRow, MatrixView } from '../api/types';
import { ANSWERS, GROUPS, groupOf, groupRows, matches, rowWhere } from '../lib/matrixView';
import { Chip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import page from '../ui/Page.module.css';
import styles from './MatrixPage.module.css';
import { PlaceChips, PlaceControls } from './PlacePicker';

function RowText({ r, view }: { r: MatrixRow; view: MatrixView }) {
  const where = rowWhere(view, r);
  return (
    <>
      <div>{r.text}</div>
      {r.source && r.source !== r.text && <div className={styles.source}>{r.source}</div>}
      {r.terms.length > 0 && <ul className={styles.terms}>{r.terms.map((t) => <li key={t}>{t}</li>)}</ul>}
      <div className={styles.meta}>{where}{r.priority && <Chip tone={r.priority === 'mandatory' ? 'warn' : 'neutral'}>{r.priority}</Chip>}</div>
    </>
  );
}

function RowAnswer({ r, bid }: { r: MatrixRow; bid: string }) {
  const decide = useDecide(bid);
  const [comment, setComment] = useState(r.comment);
  const answer = (a: string, c: string) => decide.mutate({ what: 'answer', key: r.key, answer: a as MatrixDecision['answer'], comment: c });
  return (
    <div role="cell" className={styles.answer}>
      <Picker aria-label={`Answer to ${r.ref}`} placeholder="Answer" width="size-1600" selectedKey={r.answer || null}
        onSelectionChange={(k) => answer(String(k), comment)}>
        {ANSWERS.map((a) => <Item key={a.key}>{a.label}</Item>)}
      </Picker>
      <TextField aria-label={`Comment on ${r.ref}`} placeholder="Comment for the buyer" width="100%" value={comment}
        onChange={setComment} onBlur={() => comment !== r.comment && answer(r.answer, comment)} />
      <ActionButton isQuiet onPress={() => decide.mutate({ what: 'exclude', key: r.key })}>Not a requirement</ActionButton>
      {decide.isError && <InlineError title="Not saved" error={decide.error} />}
    </div>
  );
}

function RowLine({ r, view, bid }: { r: MatrixRow; view: MatrixView; bid: string }) {
  const decide = useDecide(bid);
  const isForm = r.origin === 'form row' || r.origin === 'team';
  return (
    <div className={styles.row} role="row">
      <div className={styles.ref} role="cell">{isForm ? r.ref : ''}</div>
      <div role="cell"><RowText r={r} view={view} /></div>
      <div role="cell">
        <PlaceChips view={view} place={r.place} />
        <PlaceControls view={view} place={r.place} label={r.ref} onPlace={(targets) => decide.mutate({ what: 'row', key: r.key, targets })} />
        {decide.isError && <InlineError title="Not saved" error={decide.error} />}
      </div>
      <RowAnswer r={r} bid={bid} />
    </div>
  );
}

function Fold({ title, rows, view, bid, restore }: { title: string; rows: MatrixRow[]; view: MatrixView; bid: string; restore?: boolean }) {
  const decide = useDecide(bid);
  if (!rows.length) return null;
  return (
    <details className={styles.fold}>
      <summary>{title} <span className={styles.dim}>{rows.length}</span></summary>
      {rows.map((r) => (
        <div key={r.key} className={styles.foldRow}>
          <span className={styles.ref}>{r.ref}</span><span>{r.text}</span>
          {restore ? <ActionButton isQuiet onPress={() => decide.mutate({ what: 'include', key: r.key })}>It is a requirement</ActionButton>
            : <PlaceControls view={view} place={r.place} label={r.ref} onPlace={(targets) => decide.mutate({ what: 'row', key: r.key, targets })} />}
        </div>
      ))}
    </details>
  );
}

/** The rows, grouped by the proposal section that answers them or by the RFP section they come from. */
export function RowsPanel({ view, bid }: { view: MatrixView; bid: string }) {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState('');
  const by = groupOf(params.get('by'));
  const shown = { ...view, rows: view.rows.filter((r) => matches(r, q)) };
  const groups = groupRows(shown, by);
  return (
    <div className={styles.panel}>
      <div className={styles.tools}>
        <SearchField aria-label="Search the requirements" placeholder="Search the requirements" value={q} onChange={setQ} width="size-3400" />
        <Picker aria-label="Group" selectedKey={by} width="size-2400"
          onSelectionChange={(k) => setParams((p) => { p.set('by', String(k)); return p; }, { replace: true })}>
          {GROUPS.map((g) => <Item key={g.key}>{g.label}</Item>)}
        </Picker>
      </div>
      <Fold title="Needs a place" rows={view.unplaced.filter((r) => matches(r, q))} view={view} bid={bid} />
      <div role="table" aria-label="Requirements">
        {groups.map(([title, rows]) => (
          <section key={title} aria-label={title}>
            <h2 className={styles.group}>{title} <span className={styles.dim}>{rows.length}</span></h2>
            {rows.map((r) => <RowLine key={r.key} r={r} view={view} bid={bid} />)}
          </section>
        ))}
        {!groups.length && <div className={page.empty}>No requirement matches.</div>}
      </div>
      <Fold title="Not answered in the proposal (not in the buyer's matrix)" rows={view.outside.filter((r) => matches(r, q))} view={view} bid={bid} />
      <Fold title="Not requirements" rows={view.excluded} view={view} bid={bid} restore />
      {view.lost.length > 0 && (
        <div className={styles.warn}>{view.lost.length} of your decisions no longer match a row or section (the documents were read again). See the Changes page.</div>
      )}
    </div>
  );
}
