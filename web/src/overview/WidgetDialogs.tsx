// Making and changing a widget (docs/overview-widgets-proposal.md). The reader says what they want in words; the model
// proposes it; the reader checks the facts it would use (how many, from where, a few of them) and corrects them in words,
// and can try it after any correction to see what it writes. The categories and words behind them are never shown. Or the
// reader adds one the team kept in the library.
import {
  ActionButton, AlertDialog, Button, ButtonGroup, Content, Dialog, DialogTrigger, Divider, Heading, Item, Radio, RadioGroup,
  TabList, TabPanels, Tabs, Text, TextArea, TextField,
} from '@adobe/react-spectrum';
import { useState } from 'react';
import type { LibraryWidget, Widget, WidgetChange, WidgetPreview, WidgetScope } from '../api/types';
import {
  useAddFromLibrary, useCreateWidget, useDeleteFromLibrary, useEditWidget, useLibrary, usePreview, usePropose, useRefine, useTryWidget,
} from '../api/widgetQueries';
import { WriteupBlock } from '../chat/WriteupBlock';
import { formText, keptTry, triedAs, usesText } from '../lib/widgetsView';
import { LevelChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { TableBlock } from './TableBlock';
import styles from './WidgetDialogs.module.css';

interface Draft {
  title: string; about: string; scope: WidgetScope; preview: WidgetPreview;
  shape: 'writeup' | 'table'; columns: string[]; // how it is drawn: DEFINE proposes it, a correction can change it
  tried?: { id: string; as: string }; // the last try, and what it was written from
}

/** The try the draft keeps when it is added or saved, so it is not written again; '' when it changed since. */
const kept = (d: Draft) => keptTry(d.tried, d);

/** What a draft is written as: the fields the server needs to write, try or correct it. */
const form = (d: Draft) => ({ about: d.about, scope: d.scope, shape: d.shape, columns: d.columns });

/** The try: a table (its ID starts t_) or a write-up. */
const Tried = ({ bid, id }: { bid: string; id: string }) =>
  id.startsWith('t_') ? <TableBlock bid={bid} tableId={id} /> : <WriteupBlock bid={bid} writeupId={id} />;

/** Write the draft once, as it is now, and show what it gives. After a correction, try it again. */
function TryIt({ bid, draft, onChange }: { bid: string; draft: Draft; onChange: (d: Draft) => void }) {
  const attempt = useTryWidget(bid);
  const run = () => {
    const as = triedAs(draft);
    attempt.mutate(form(draft), { onSuccess: (r) => onChange({ ...draft, tried: { id: r.table_id || r.writeup_id, as } }) });
  };
  const changed = draft.tried && !kept(draft);
  return (
    <section className={styles.trial} aria-label="Try it">
      <div className={styles.trialHead}>
        <Button variant="secondary" isPending={attempt.isPending} isDisabled={draft.preview.count === 0 || !draft.about.trim()} onPress={run}>
          {draft.tried ? 'Try it again' : 'Try it'}
        </Button>
        <span className={styles.hint}>Writes it once from these facts, so you see it before it is added. Nothing on the bid changes.</span>
      </div>
      {attempt.isError && <InlineError title="It could not be tried" error={attempt.error} />}
      {changed && <p className={styles.warn}>Changed since this try: try it again to see the change.</p>}
      {draft.tried && <div className={changed ? styles.dim : undefined}><Tried bid={bid} id={draft.tried.id} /></div>}
    </section>
  );
}

/** One correction: what the model says it did, the count before and after, and the facts it left out and took in. */
interface Correction { did: string; from: number; to: number; change: WidgetChange }

function ChangedFacts({ label, facts, count }: { label: string; facts: WidgetChange['dropped']; count: number }) {
  if (count === 0) return null;
  return (
    <details open className={styles.changed}>
      <summary>{label}: {count} {count === 1 ? 'fact' : 'facts'}</summary>
      <ul aria-label={label}>{facts.map((f) => <li key={f.fact_id}><LevelChip level={f.level} /> {f.text}</li>)}</ul>
      {count > facts.length && <p className={styles.more}>and {count - facts.length} more</p>}
    </details>
  );
}

function CorrectionItem({ c }: { c: Correction }) {
  return (
    <li>
      <span className={styles.did}>{c.did} ({c.from} → {c.to} facts)</span>
      <ChangedFacts label="Left out" facts={c.change.dropped} count={c.change.dropped_count} />
      <ChangedFacts label="Taken in" facts={c.change.added} count={c.change.added_count} />
    </li>
  );
}

/** The facts a widget would use, and a box to correct them in words. Each correction lists the facts it left out and took
 * in, so a cut too far is seen and can be asked back. */
function FactsCheck({ bid, draft, onChange }: { bid: string; draft: Draft; onChange: (d: Draft) => void }) {
  const refine = useRefine(bid);
  const [said, setSaid] = useState('');
  const [log, setLog] = useState<Correction[]>([]);
  const p = draft.preview;
  const apply = () => refine.mutate({ ...form(draft), said }, {
    onSuccess: (r) => {
      setLog([...log, { did: r.did, from: p.count, to: r.preview.count, change: r.change }]);
      onChange({ ...draft, scope: r.scope, shape: r.shape, columns: r.columns, preview: r.preview });
      setSaid('');
    },
  });
  return (
    <section className={styles.facts} aria-label="The facts it uses">
      <p className={styles.uses}><strong>{usesText(p.count, p.sources)}</strong></p>
      {p.count === 0 && <p className={styles.warn}>No fact fits yet, so nothing would be written. Say below what it should take in.</p>}
      <ul className={styles.samples}>
        {p.samples.map((f) => <li key={f.fact_id}><LevelChip level={f.level} /> {f.text}</li>)}
      </ul>
      {p.count > p.samples.length && <p className={styles.more}>and {p.count - p.samples.length} more</p>}
      {log.length > 0 && <ul className={styles.log} aria-label="Corrections">{log.map((c, i) => <CorrectionItem key={i} c={c} />)}</ul>}
      <form className={styles.refine} onSubmit={(e) => { e.preventDefault(); if (said.trim()) apply(); }}>
        <TextField label="Not quite? Say what to add or leave out" value={said} onChange={setSaid} width="100%"
          placeholder="For example: also include cyber insurance; leave out our own notes" />
        <Button type="submit" variant="secondary" isDisabled={!said.trim() || refine.isPending}>Apply</Button>
      </form>
      {refine.isError && <InlineError title="The correction could not be made" error={refine.error} />}
    </section>
  );
}

function DraftFields({ bid, draft, onChange }: { bid: string; draft: Draft; onChange: (d: Draft) => void }) {
  return (
    <div className={styles.form}>
      <TextField label="Title" value={draft.title} onChange={(title) => onChange({ ...draft, title })} width="100%" />
      <TextArea label="What it should show" value={draft.about} onChange={(about) => onChange({ ...draft, about })} width="100%" />
      <p className={styles.drawn}><span className={styles.hint}>Drawn as</span> <strong>{formText(draft.shape, draft.columns)}</strong></p>
      <FactsCheck bid={bid} draft={draft} onChange={onChange} />
      <TryIt bid={bid} draft={draft} onChange={onChange} />
    </div>
  );
}

function Describe({ bid, close }: { bid: string; close: () => void }) {
  const propose = usePropose(bid);
  const create = useCreateWidget(bid);
  const [asked, setAsked] = useState('');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [keep, setKeep] = useState<'bid' | 'library'>('bid');
  const add = () => draft && create.mutate({
    ...form(draft), title: draft.title, refresh: 'on_open', library: keep === 'library', tried: kept(draft),
  },
    { onSuccess: close });
  return (
    <div className={styles.tab}>
      {!draft ? (
        <>
          <TextArea label="What should it show?" value={asked} onChange={setAsked} width="100%" autoFocus
            placeholder="For example: each insurance cover the contract asks for, with its minimum limit" />
          {propose.isError && <InlineError title="It could not be proposed" error={propose.error} />}
          <ButtonGroup align="end">
            <Button variant="secondary" onPress={close}>Cancel</Button>
            <Button variant="accent" isPending={propose.isPending} isDisabled={!asked.trim()}
              onPress={() => propose.mutate(asked, { onSuccess: (p) => setDraft(p) })}>Propose</Button>
          </ButtonGroup>
        </>
      ) : (
        <>
          <p className={styles.lead}>Proposed from your words. Check the facts it would use before it is written.</p>
          <DraftFields bid={bid} draft={draft} onChange={setDraft} />
          <RadioGroup label="Keep it" orientation="horizontal" value={keep} onChange={(v) => setKeep(v as 'bid' | 'library')}>
            <Radio value="bid">On this bid only</Radio>
            <Radio value="library">In the library, for every bid</Radio>
          </RadioGroup>
          {create.isError && <InlineError title="The widget could not be added" error={create.error} />}
          <ButtonGroup align="end">
            <Button variant="secondary" onPress={() => setDraft(null)}>Start again</Button>
            <Button variant="accent" isPending={create.isPending} isDisabled={!draft.title.trim() || draft.preview.count === 0} onPress={add}>
              {kept(draft) ? 'Add it as tried' : 'Add and write it'}
            </Button>
          </ButtonGroup>
        </>
      )}
    </div>
  );
}

function LibraryItem({ bid, x, close }: { bid: string; x: LibraryWidget; close: () => void }) {
  const add = useAddFromLibrary(bid);
  const del = useDeleteFromLibrary(bid);
  return (
    <li className={styles.libItem} aria-label={x.title}>
      <div className={styles.libText}>
        <div className={styles.libTitle}>{x.title}</div>
        <div className={styles.hint}>{x.about}</div>
        <div className={styles.faint}>{usesText(x.preview.count, x.preview.sources)} · {x.made}</div>
        {(add.error ?? del.error) && <InlineError title="That did not work" error={add.error ?? del.error} />}
      </div>
      <div className={styles.libButtons}>
        {/* Closes from the promise, not mutate's onSuccess: the item leaves the list (it is shown now) before that would run. */}
        <Button variant="secondary" isPending={add.isPending} onPress={() => void add.mutateAsync(x.id).then(close, () => undefined)}>Add</Button>
        <DialogTrigger>
          <ActionButton isQuiet aria-label={`Delete ${x.title} from the library`}>Delete</ActionButton>
          <AlertDialog variant="destructive" title={`Delete “${x.title}”?`} primaryActionLabel="Delete" cancelLabel="Cancel"
            onPrimaryAction={() => del.mutate(x.id)}>
            It goes from the library and from every bid that shows it. What was written for it stays in each bid’s chat folder.
          </AlertDialog>
        </DialogTrigger>
      </div>
    </li>
  );
}

function FromLibrary({ bid, close }: { bid: string; close: () => void }) {
  const library = useLibrary(bid);
  const items = (library.data ?? []).filter((x) => !x.shown);
  return (
    <div className={styles.tab}>
      {library.isError && <InlineError title="The library could not be loaded" error={library.error} />}
      {library.data && items.length === 0 && <p className={styles.hint}>Nothing to add: the library is empty, or every widget in it is already on this bid.</p>}
      <ul className={styles.libList}>{items.map((x) => <LibraryItem key={x.id} bid={bid} x={x} close={close} />)}</ul>
      <ButtonGroup align="end"><Button variant="secondary" onPress={close}>Close</Button></ButtonGroup>
    </div>
  );
}

/** Add a widget: describe one, or take one from the library. */
export function AddWidgetDialog({ bid, close }: { bid: string; close: () => void }) {
  return (
    <Dialog size="L">
      <Heading>Add a widget</Heading>
      <Divider />
      <Content>
        <Tabs aria-label="How to add a widget">
          <TabList>
            <Item key="describe"><Text>Describe one</Text></Item>
            <Item key="library"><Text>From the library</Text></Item>
          </TabList>
          <TabPanels>
            <Item key="describe"><Describe bid={bid} close={close} /></Item>
            <Item key="library"><FromLibrary bid={bid} close={close} /></Item>
          </TabPanels>
        </Tabs>
      </Content>
    </Dialog>
  );
}

/** Change a widget's title, what it shows, the facts it uses, or how it is drawn. */
export function EditWidgetDialog({ bid, w, close }: { bid: string; w: Widget; close: () => void }) {
  const preview = usePreview(bid, w.scope, true);
  const edit = useEditWidget(bid);
  const [draft, setDraft] = useState<Draft | null>(null);
  const shape = w.shape === 'table' ? 'table' : 'writeup';
  const current = draft ?? (preview.data ? { title: w.title, about: w.about, scope: w.scope, shape, columns: w.columns, preview: preview.data } : null);
  const save = () => current && edit.mutate({
    id: w.id, fields: { ...form(current), title: current.title, refresh: w.refresh, tried: kept(current) },
  },
    { onSuccess: close });
  return (
    <Dialog size="L">
      <Heading>Edit “{w.title}”</Heading>
      <Divider />
      <Content>
        {w.origin === 'library' && <p className={styles.lead}>A library widget: a change shows on every bid that has it, and each is written again.</p>}
        {preview.isError && <InlineError title="Its facts could not be loaded" error={preview.error} />}
        {current && <DraftFields bid={bid} draft={current} onChange={setDraft} />}
        {edit.isError && <InlineError title="The widget could not be saved" error={edit.error} />}
      </Content>
      <ButtonGroup>
        <Button variant="secondary" onPress={close}>Cancel</Button>
        <Button variant="accent" isPending={edit.isPending} isDisabled={!current || !current.title.trim()} onPress={save}>Save</Button>
      </ButtonGroup>
    </Dialog>
  );
}
