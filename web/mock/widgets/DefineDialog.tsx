import { useMemo, useState } from 'react';
import {
  Button, ButtonGroup, Checkbox, CheckboxGroup, Content, Dialog, Divider, Footer, Heading, Item, Picker, ProgressCircle,
  Radio, RadioGroup, TabList, TabPanels, Tabs, TextArea, TextField,
} from '@adobe/react-spectrum';
import { Chip } from '../ui/Chip';
import { CATEGORIES, REFRESH, SHAPES, define, scopeText, select, shapeLabel, type Refresh, type Scope, type Shape, type WidgetDef } from './model';
import { useWidgets } from './store';
import styles from './Dialogs.module.css';

interface Draft { title: string; about: string; scope: Scope; shape: Shape; rows: string; refresh: Refresh }

const toDraft = (d: Pick<WidgetDef, 'title' | 'about' | 'scope' | 'shape' | 'rows' | 'refresh'>): Draft =>
  ({ title: d.title, about: d.about, scope: structuredClone(d.scope), shape: d.shape, rows: (d.rows ?? []).join('\n'), refresh: d.refresh });

/** The fields of a definition, with the facts it would use right now. */
function DraftForm({ draft, set, readOnly }: { draft: Draft; set: (d: Draft) => void; readOnly?: boolean }) {
  const facts = useMemo(() => select(draft.scope), [draft.scope]);
  return (
    <div className={styles.form}>
      <TextField label="Title" value={draft.title} onChange={(title) => set({ ...draft, title })} width="100%" isReadOnly={readOnly} />
      <TextArea label="What to summarise (the prompt’s task)" value={draft.about} onChange={(about) => set({ ...draft, about })} width="100%" isReadOnly={readOnly} />
      <CheckboxGroup label="From facts in these categories (none = every category)" orientation="horizontal" value={draft.scope.codes}
        onChange={(codes) => set({ ...draft, scope: { ...draft.scope, codes } })} isReadOnly={readOnly}>
        {CATEGORIES.map((c) => <Checkbox key={c.code} value={c.code}>{c.label}</Checkbox>)}
      </CheckboxGroup>
      <TextField label="That mention any of these words (comma-separated, optional)" value={draft.scope.words.join(', ')} width="100%" isReadOnly={readOnly}
        onChange={(v) => set({ ...draft, scope: { ...draft.scope, words: v.split(',').map((x) => x.trim()).filter(Boolean) } })} />
      <div className={styles.preview} role="status">
        <strong>{facts.length} facts on Durham</strong> match: {scopeText(draft.scope)}.
        {facts.length > 0 && (
          <ul className={styles.sample}>{facts.slice(0, 3).map((f) => <li key={f.fact_id}>{f.text.length > 120 ? `${f.text.slice(0, 117)}…` : f.text}</li>)}</ul>
        )}
        {facts.length === 0 && <div className={styles.warn}>Nothing would be written: widen the categories or the words.</div>}
      </div>
      <div className={styles.twoCols}>
        <Picker label="Drawn as" selectedKey={draft.shape} onSelectionChange={(k) => set({ ...draft, shape: k as Shape })} width="100%" isDisabled={readOnly}>
          {SHAPES.map((s) => <Item key={s.key} textValue={s.label}>{s.label}</Item>)}
        </Picker>
        <Picker label="Written" selectedKey={draft.refresh} onSelectionChange={(k) => set({ ...draft, refresh: k as Refresh })} width="100%" isDisabled={readOnly}>
          {REFRESH.map((r) => <Item key={r.key}>{r.label}</Item>)}
        </Picker>
      </div>
      <p className={styles.hint}>{SHAPES.find((s) => s.key === draft.shape)?.hint}. The model fills it; every figure is checked against the facts it cites.</p>
      {draft.shape === 'rows' && (
        <TextArea label="Row names, one per line" value={draft.rows} onChange={(rows) => set({ ...draft, rows })} width="100%" isReadOnly={readOnly} />
      )}
    </div>
  );
}

const rowsOf = (d: Draft) => (d.shape === 'rows' ? d.rows.split('\n').map((r) => r.trim()).filter(Boolean) : undefined);

/** Add a widget: describe it (the model proposes a definition you check) or pick one from the library. */
export function AddDialog({ close, onAdded }: { close: () => void; onAdded: (id: string) => void }) {
  const w = useWidgets();
  const [text, setText] = useState('');
  const [thinking, setThinking] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [where, setWhere] = useState<'bid' | 'library'>('bid');
  const unused = w.s.library.filter((d) => !w.shown(d.id));

  const propose = () => {
    setThinking(true);
    window.setTimeout(() => { setDraft(toDraft(define(text))); setThinking(false); }, 900);
  };
  const create = () => {
    if (!draft) return;
    const id = w.create({ title: draft.title, about: draft.about, scope: draft.scope, shape: draft.shape, rows: rowsOf(draft), refresh: draft.refresh, made: where === 'library' ? 'Added from a description; saved to the library' : 'Added from a description on Durham' }, { library: where === 'library', show: true });
    close(); onAdded(id);
  };

  return (
    <Dialog size="L">
      <Heading>Add a widget</Heading>
      <Divider />
      <Content>
        <Tabs aria-label="How to add">
          <TabList>
            <Item key="describe">Describe one</Item>
            <Item key="library">From the library ({unused.length})</Item>
          </TabList>
          <TabPanels>
            <Item key="describe">
              <div className={styles.tab}>
                {!draft && (
                  <>
                    <TextArea label="What should it show?" value={text} onChange={setText} width="100%" autoFocus
                      placeholder="For example: each insurance cover with its minimum limit, as a table" />
                    <div className={styles.examples}>
                      {['Each insurance cover with its minimum limit, as a table', 'Open actions from our notes, with owners', 'Training the City expects', 'Everything about pricing and payment'].map((e) => (
                        <button key={e} type="button" className={styles.example} onClick={() => setText(e)}>{e}</button>
                      ))}
                    </div>
                    {thinking && <div className={styles.thinking}><ProgressCircle size="S" isIndeterminate aria-label="Proposing" /> Proposing a definition from your words…</div>}
                  </>
                )}
                {draft && (
                  <>
                    <p className={styles.lead}>The model proposed this from your words. Check which facts it would use before anything is written.</p>
                    <DraftForm draft={draft} set={setDraft} />
                    <RadioGroup label="Keep it" value={where} onChange={(v) => setWhere(v as 'bid' | 'library')} orientation="horizontal">
                      <Radio value="bid">On Durham only</Radio>
                      <Radio value="library">In the library, for every bid</Radio>
                    </RadioGroup>
                  </>
                )}
              </div>
            </Item>
            <Item key="library">
              <div className={styles.tab}>
                {unused.length === 0 && <p className={styles.hint}>Every library widget is already on this Overview.</p>}
                <ul className={styles.libList}>
                  {unused.map((d) => (
                    <li key={d.id} className={styles.libItem}>
                      <div>
                        <div className={styles.libTitle}>{d.title} <Chip tone="neutral">{shapeLabel(d.shape)}</Chip></div>
                        <div className={styles.hint}>{d.about}</div>
                        <div className={styles.faint}>{select(d.scope).length} facts on Durham · {d.made}</div>
                      </div>
                      <Button variant="secondary" onPress={() => { w.add(d.id); close(); onAdded(d.id); }}>Add</Button>
                    </li>
                  ))}
                </ul>
              </div>
            </Item>
          </TabPanels>
        </Tabs>
      </Content>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Cancel</Button>
        {!draft && <Button variant="accent" onPress={propose} isDisabled={!text.trim() || thinking}>Propose</Button>}
        {draft && <Button variant="secondary" onPress={() => setDraft(null)}>Start again</Button>}
        {draft && <Button variant="accent" onPress={create} isDisabled={!draft.title.trim() || select(draft.scope).length === 0}>Add and write it</Button>}
      </ButtonGroup>
    </Dialog>
  );
}

/** Edit a widget's definition. A built-in cannot be changed (it is the parity reference): copy it instead. */
export function EditDialog({ id, close, onCopied }: { id: string; close: () => void; onCopied: (id: string) => void }) {
  const w = useWidgets();
  const d = w.def(id)!;
  const [draft, setDraft] = useState<Draft>(toDraft(d));
  const builtin = d.origin === 'builtin';
  return (
    <Dialog size="L">
      <Heading>{builtin ? `How “${d.title}” is made` : `Edit “${d.title}”`}</Heading>
      <Divider />
      <Content>
        {builtin && <p className={styles.lead}>Built-in widgets are the same on every bid and are not edited. Copy one to change its prompt, facts or shape.</p>}
        {d.origin === 'library' && <p className={styles.lead}>This is a library widget: a change applies to every bid that shows it, and marks them out of date.</p>}
        <DraftForm draft={draft} set={setDraft} readOnly={builtin} />
      </Content>
      <Footer><span className={styles.faint}>{d.made} · version {d.version}</span></Footer>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>{builtin ? 'Close' : 'Cancel'}</Button>
        {builtin && <Button variant="accent" onPress={() => { const c = w.copy(id); w.add(c); close(); onCopied(c); }}>Copy to this bid</Button>}
        {!builtin && <Button variant="accent" onPress={() => { w.update(id, { title: draft.title, about: draft.about, scope: draft.scope, shape: draft.shape, rows: rowsOf(draft), refresh: draft.refresh }); close(); }}>Save</Button>}
      </ButtonGroup>
    </Dialog>
  );
}

/** Save a bid's widget to the library: what is kept and what is not. */
export function SaveDialog({ id, close }: { id: string; close: () => void }) {
  const w = useWidgets();
  const d = w.def(id)!;
  const twin = w.s.library.find((x) => x.title.toLowerCase() === d.title.toLowerCase() || (x.shape === d.shape && x.scope.codes.join() === d.scope.codes.join() && x.scope.words.join() === d.scope.words.join()));
  return (
    <Dialog>
      <Heading>Save “{d.title}” to the library</Heading>
      <Divider />
      <Content>
        <p>Every bid can then add it. On another bid it is written again from that bid’s own facts.</p>
        <ul className={styles.kept}>
          <li><strong>Kept:</strong> what it asks for, its categories and words, how it is drawn.</li>
          <li><strong>Not kept:</strong> Durham’s facts and what was written from them.</li>
        </ul>
        {twin && <p className={styles.warn}>The library already has “{twin.title}” ({shapeLabel(twin.shape)}, {scopeText(twin.scope)}). Saving keeps both.</p>}
      </Content>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Cancel</Button>
        <Button variant="accent" onPress={() => { w.toLibrary(id); close(); }}>Save to library</Button>
      </ButtonGroup>
    </Dialog>
  );
}
