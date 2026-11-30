import { useState } from 'react';
import { Button, ButtonGroup, Checkbox, CheckboxGroup, Item, Picker, TextArea, TextField } from '@adobe/react-spectrum';
import type { Fact } from '../api/types';
import { CATEGORY_NAMES } from '../lib/categories';
import { FLAGS } from '../lib/factsView';
import styles from './FactForm.module.css';

export interface FactFormValues { category: string; text: string; flags: string[]; note: string; reason: string; citationIds: string }

const CODES = Object.keys(CATEGORY_NAMES);

const initial = (f: Fact | undefined): FactFormValues => ({
  category: f ? f.category : 'R', text: f ? f.text : '', flags: f ? f.flags : [], note: f ? f.note : '', reason: '', citationIds: '',
});

/** The form to edit a fact, or (with no `fact`) to add one. A category or flag the form does not offer is kept choosable when the fact has it. */
export function FactForm({ fact, busy, onSubmit, onCancel }: { fact?: Fact; busy: boolean; onSubmit: (v: FactFormValues) => void; onCancel: () => void }) {
  const [v, setV] = useState(() => initial(fact));
  const set = (change: Partial<FactFormValues>) => setV((cur) => ({ ...cur, ...change }));
  const codes = CODES.includes(v.category) ? CODES : [...CODES, v.category];
  const flagChoices = [...new Set([...FLAGS, ...v.flags])];
  return (
    <form className={styles.form} onSubmit={(e) => { e.preventDefault(); if (v.text.trim()) onSubmit({ ...v, text: v.text.trim() }); }}>
      <TextArea label="Fact text" value={v.text} onChange={(text) => set({ text })} isRequired width="100%" />
      <Picker label="Category" selectedKey={v.category} onSelectionChange={(k) => set({ category: String(k) })}>
        {codes.map((c) => <Item key={c}>{`${c}: ${CATEGORY_NAMES[c] ?? c}`}</Item>)}
      </Picker>
      <CheckboxGroup label="Flags" orientation="horizontal" value={v.flags} onChange={(flags) => set({ flags })}>
        {flagChoices.map((f) => <Checkbox key={f} value={f}>{f}</Checkbox>)}
      </CheckboxGroup>
      <TextArea label="Note" value={v.note} onChange={(note) => set({ note })} width="100%" />
      {fact
        ? <TextField label="Why are you changing this? (optional)" value={v.reason} onChange={(reason) => set({ reason })} width="100%" />
        : <TextField label="Cited unit IDs (optional, separated by commas)" value={v.citationIds} onChange={(citationIds) => set({ citationIds })} width="100%" />}
      <ButtonGroup>
        <Button type="submit" variant="accent" isDisabled={busy || !v.text.trim()}>{fact ? 'Save change' : 'Add fact'}</Button>
        <Button variant="secondary" onPress={onCancel}>Cancel</Button>
      </ButtonGroup>
    </form>
  );
}
