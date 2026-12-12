// The bar that appears with sections ticked: set one field to one value on all of them in one call; and the line that says what changed, with Undo.
import { useState } from 'react';
import { FIELDS, STATUS_LIST, ownerNames, type Field } from '../lib/outlinePlan';
import type { LivePart } from '../lib/outlineLive';
import styles from './plan.module.css';
import outline from './outline.module.css';

/** The value box of the field being set. */
function Value({ field, value, set, people }: { field: Field; value: string; set: (v: string) => void; people: string[] }) {
  if (field === 'status') {
    return <select aria-label="New value" value={value} onChange={(e) => set(e.currentTarget.value)}>{STATUS_LIST.map((s) => <option key={s}>{s}</option>)}</select>;
  }
  if (field === 'due') return <input type="date" aria-label="New value" value={value} onChange={(e) => set(e.currentTarget.value)} />;
  return (
    <>
      <input aria-label="New value" list={field === 'budget' ? undefined : 'plan-people'} inputMode={field === 'budget' ? 'numeric' : undefined} value={value}
        placeholder={field === 'budget' ? 'pages, or empty to clear' : 'name, or empty to clear'} onChange={(e) => set(e.currentTarget.value)} />
      <datalist id="plan-people">{people.map((n) => <option key={n} value={n} />)}</datalist>
    </>
  );
}

export interface Applied { field: Field; value: string; text: string; undo: () => void }

export function BulkBar({ n, parts, apply, clear }: { n: number; parts: LivePart[]; apply: (field: Field, value: string) => void; clear: () => void }) {
  const [field, setField] = useState<Field>('owner');
  const [value, setValue] = useState('');
  const people = ownerNames([...parts, ...parts.map((p) => ({ owner: p.reviewer }))]);
  const pick = (f: Field) => { setField(f); setValue(f === 'status' ? STATUS_LIST[0] : ''); };
  if (n === 0) return null;
  return (
    <div className={styles.bulk} role="group" aria-label="Change the ticked sections">
      <b>{n} section{n === 1 ? '' : 's'} selected</b><span>Set</span>
      <select aria-label="Field to set" value={field} onChange={(e) => pick(e.currentTarget.value as Field)}>{FIELDS.map((f) => <option key={f.key} value={f.key}>{f.name}</option>)}</select>
      <span>to</span>
      <Value field={field} value={value} set={setValue} people={people} />
      <button type="button" className={outline.btn} onClick={() => apply(field, value.trim())}>Apply to {n}</button>
      <span className={outline.grow} />
      <button type="button" className={outline.linkBtn} onClick={clear}>Clear selection</button>
    </div>
  );
}

export function AppliedLine({ done }: { done: Applied }) {
  return (
    <div className={styles.did} role="status">
      <b>Changed</b> · {done.text} <button type="button" className={outline.linkBtn} onClick={done.undo}>Undo</button>
    </div>
  );
}
