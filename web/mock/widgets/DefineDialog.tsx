import { useMemo, useState } from 'react';
import {
  Button, ButtonGroup, Content, Dialog, Divider, Footer, Heading, Item, Picker, ProgressCircle,
  Radio, RadioGroup, TabList, TabPanels, Tabs, TextArea, TextField,
} from '@adobe/react-spectrum';
import { Chip } from '../ui/Chip';
import { REFRESH, SHAPES, define, refine, scopeText, select, shapeLabel, sourcesOf, type Refresh, type Scope, type Shape, type WidgetDef } from './model';
import { useWidgets } from './store';
import styles from './Dialogs.module.css';

interface Draft { title: string; about: string; scope: Scope; shape: Shape; rows: string; refresh: Refresh }

const toDraft = (d: Pick<WidgetDef, 'title' | 'about' | 'scope' | 'shape' | 'rows' | 'refresh'>): Draft =>
  ({ title: d.title, about: d.about, scope: structuredClone(d.scope), shape: d.shape, rows: (d.rows ?? []).join('\n'), refresh: d.refresh });

const LEVEL: Record<number, { label: string; tone: 'accent' | 'info' | 'internal' }> = {
  1: { label: 'RFP', tone: 'accent' }, 2: { label: 'Call', tone: 'info' }, 3: { label: 'Team', tone: 'info' }, 4: { label: 'Our notes', tone: 'internal' },
};

/** What the reader checks: the facts the widget would use, where they come from, and a way to correct them in words. */
function FactsPreview({ draft, set, readOnly }: { draft: Draft; set: (d: Draft) => void; readOnly?: boolean }) {
  const facts = useMemo(() => select(draft.scope), [draft.scope]);
  const [said, setSaid] = useState('');
  const [log, setLog] = useState<string[]>([]);
  const [all, setAll] = useState(false);
  const apply = () => {
    const before = facts.length;
    const r = refine(draft.scope, said);
    const after = select(r.scope).length;
    setLog([...log, `${r.did}: ${before} → ${after} facts`]);
    set({ ...draft, scope: r.scope });
    setSaid('');
  };
  return (
    <div className={styles.preview} role="group" aria-label="The facts it will use">
      <div className={styles.previewHead}>
        <strong>Uses {facts.length} {facts.length === 1 ? 'fact' : 'facts'} on Durham</strong>
        {facts.length > 0 && <span className={styles.hint}>{sourcesOf(facts)}</span>}
      </div>
      {facts.length === 0 && <div className={styles.warn}>No fact fits yet, so nothing would be written. Say what it should take in below.</div>}
      <ul className={styles.sample}>
        {facts.slice(0, all ? 40 : 4).map((f) => (
          <li key={f.fact_id}><Chip tone={LEVEL[f.level ?? 1]?.tone ?? 'neutral'}>{LEVEL[f.level ?? 1]?.label ?? 'Other'}</Chip> {f.text.length > 130 ? `${f.text.slice(0, 127)}…` : f.text}</li>
        ))}
      </ul>
      {facts.length > 4 && <button type="button" className={styles.more} onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${Math.min(facts.length, 40)}${facts.length > 40 ? ' of ' + facts.length : ''}`}</button>}
      {log.length > 0 && <ul className={styles.log}>{log.map((l, i) => <li key={i}>✓ {l}</li>)}</ul>}
      {!readOnly && (
        <form className={styles.refine} onSubmit={(e) => { e.preventDefault(); if (said.trim()) apply(); }}>
          <TextField aria-label="Correct the facts" value={said} onChange={setSaid} width="100%" placeholder="Not quite? Say so: “also include cyber insurance”, “leave out our notes”" />
          <Button type="submit" variant="secondary" isDisabled={!said.trim()}>Apply</Button>
        </form>
      )}
    </div>
  );
}

/** The fields of a definition. The filter behind the facts is saved, not shown; whoever looks after the library can open it. */
function DraftForm({ draft, set, advanced }: { draft: Draft; set: (d: Draft) => void; advanced?: boolean }) {
  const [filter, setFilter] = useState(false);
  return (
    <div className={styles.form}>
      <TextField label="Title" value={draft.title} onChange={(title) => set({ ...draft, title })} width="100%" />
      <TextArea label="What it should show" value={draft.about} onChange={(about) => set({ ...draft, about })} width="100%" />
      <FactsPreview draft={draft} set={set} />
      <div className={styles.twoCols}>
        <Picker label="Drawn as" selectedKey={draft.shape} onSelectionChange={(k) => set({ ...draft, shape: k as Shape })} width="100%">
          {SHAPES.map((s) => <Item key={s.key} textValue={s.label}>{s.label}</Item>)}
        </Picker>
        <Picker label="Written" selectedKey={draft.refresh} onSelectionChange={(k) => set({ ...draft, refresh: k as Refresh })} width="100%">
          {REFRESH.map((r) => <Item key={r.key}>{r.label}</Item>)}
        </Picker>
      </div>
      <p className={styles.hint}>{SHAPES.find((s) => s.key === draft.shape)?.hint}. The model fills it; every figure is checked against the facts it cites.</p>
      {draft.shape === 'rows' && (
        <TextArea label="Row names, one per line" value={draft.rows} onChange={(rows) => set({ ...draft, rows })} width="100%" />
      )}
      {advanced && (
        <div>
          <button type="button" className={styles.more} aria-expanded={filter} onClick={() => setFilter(!filter)}>{filter ? 'Hide' : 'Show'} the filter it runs on every bid</button>
          {filter && <p className={styles.filter}>{scopeText(draft.scope)}{draft.scope.without?.length ? `; not mentioning ${draft.scope.without.join(', ')}` : ''}{draft.scope.skipLevels?.length ? '; leaving out ' + draft.scope.skipLevels.map((l) => LEVEL[l]?.label ?? l).join(', ') : ''}.</p>}
        </div>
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
                    <p className={styles.lead}>The model proposed this from your words. Check the facts it would use before anything is written, and correct them in words if they are not right.</p>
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
                        <div className={styles.faint}>Would use {select(d.scope).length} facts on Durham: {sourcesOf(select(d.scope))} · {d.made}</div>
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

/** A built-in, shown as text: its prompt, rows and shape come from the app's prompt files and are the same on every bid. */
function BuiltinView({ d, close }: { d: WidgetDef; close: () => void }) {
  const draft = toDraft(d);
  return (
    <Dialog size="L">
      <Heading>How “{d.title}” is made</Heading>
      <Divider />
      <Content>
        <p className={styles.lead}>A built-in widget. Its prompt is part of the app, the same on every bid, and cannot be changed here. For a different summary, add a widget of your own.</p>
        <dl className={styles.fixed}>
          <div><dt>Shows</dt><dd>{d.about}</dd></div>
          {d.rows?.length ? <div><dt>Rows</dt><dd>{d.rows.join(' · ')}</dd></div> : null}
          <div><dt>Drawn as</dt><dd>{shapeLabel(d.shape)}</dd></div>
          <div><dt>Written</dt><dd>{REFRESH.find((r) => r.key === d.refresh)?.label}</dd></div>
        </dl>
        {d.shape !== 'tiles' && <FactsPreview draft={draft} set={() => undefined} readOnly />}
      </Content>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Close</Button>
      </ButtonGroup>
    </Dialog>
  );
}

/** Edit a widget's definition. A built-in is only shown, never edited (it is the parity reference). */
export function EditDialog({ id, close }: { id: string; close: () => void }) {
  const w = useWidgets();
  const d = w.def(id)!;
  const [draft, setDraft] = useState<Draft>(toDraft(d));
  if (d.origin === 'builtin') return <BuiltinView d={d} close={close} />;
  return (
    <Dialog size="L">
      <Heading>Edit “{d.title}”</Heading>
      <Divider />
      <Content>
        {d.origin === 'library' && <p className={styles.lead}>This is a library widget: a change applies to every bid that shows it, and marks them out of date.</p>}
        <DraftForm draft={draft} set={setDraft} advanced={d.origin === 'library'} />
      </Content>
      <Footer><span className={styles.faint}>{d.made} · version {d.version}</span></Footer>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Cancel</Button>
        <Button variant="accent" onPress={() => { w.update(id, { title: draft.title, about: draft.about, scope: draft.scope, shape: draft.shape, rows: rowsOf(draft), refresh: draft.refresh }); close(); }}>Save</Button>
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
          <li><strong>Kept:</strong> what it asks for, how it picks its facts, and how it is drawn.</li>
          <li><strong>Not kept:</strong> Durham’s facts and what was written from them.</li>
        </ul>
        {twin && <p className={styles.warn}>The library already has “{twin.title}” ({shapeLabel(twin.shape)}, {select(twin.scope).length} facts on Durham). Saving keeps both.</p>}
      </Content>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Cancel</Button>
        <Button variant="accent" onPress={() => { w.toLibrary(id); close(); }}>Save to library</Button>
      </ButtonGroup>
    </Dialog>
  );
}
