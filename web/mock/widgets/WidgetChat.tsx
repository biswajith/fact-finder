import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ActionButton, Button, TextField } from '@adobe/react-spectrum';
import Close from '@spectrum-icons/workflow/Close';
import { Chip } from '../ui/Chip';
import { sections } from '../durham';
import { BodyView, ChecksLine } from './WidgetCard';
import { select, shapeLabel, sourcesOf, write, type Refresh, type Scope, type Shape, type WidgetDef, type Written } from './model';
import { useWidgets } from './store';
import styles from './WidgetChat.module.css';

interface Draft { id: string; title: string; about: string; scope: Scope; shape: Shape; refresh: Refresh }
interface Attach { draft: Draft; written: Written; pinned?: boolean; saved?: boolean }
interface Plan { steps: string[]; answer?: 'yes' | 'no' }
interface Msg { id: string; role: 'user' | 'assistant'; text?: string; tools?: string[]; shownTools?: number; attach?: Attach; plan?: Plan; busy?: boolean }

const KEY = 'widgets-mock-chat-v1';
const STEP_MS = 550;

const sc = (codes: string[], words: string[] = []): Scope => ({ codes, words, flags: [] });
const asDef = (d: Draft): WidgetDef => ({ ...d, origin: 'bid', version: 1, made: '' });

const INSURANCE: Draft = { id: 'chat_insurance', title: 'Insurance requirements', about: 'Summarise the insurance requirements with their amounts', scope: sc(['C'], ['insurance', 'liability', 'insured']), shape: 'table', refresh: 'by_hand' };
const INSURANCE_CHART: Draft = { id: 'chat_insurance_chart', title: 'Insurance minimums', about: 'Chart the insurance minimums', scope: sc(['C'], ['insurance', 'liability']), shape: 'chart', refresh: 'by_hand' };
const COMPETITORS: Draft = { id: 'chat_competitors', title: 'Where we stand against competitors', about: 'What should the writer stress against the competitors?', scope: sc(['COMPETITOR', 'PRIORITY', 'ACTION'], ['compet', 'integrator', 'brightline', 'reference', 'utility billing']), shape: 'writeup', refresh: 'by_hand' };
const EVALUATION: Draft = { id: 'chat_evaluation', title: 'Evaluation criteria', about: 'Chart the evaluation weights', scope: sc(['E']), shape: 'list', refresh: 'by_hand' };

interface Reply { tools: string[]; text?: string; attach?: Draft; plan?: string[] }

/** The requests the mock's chat knows. The real chat decides with the model; these replies are what it would say. */
function reply(q: string, overview: string[]): Reply {
  const t = q.toLowerCase();
  if (/(chart|graph|bar)/.test(t) && /insur|liabil/.test(t)) return {
    tools: ['Searched the facts: insurance, liability (16 found)', 'Drew a chart: 6 values proposed', 'Checked every value against its facts: 5 drawn, 1 not drawn'],
    text: 'Here are the minimum limits. The $5 million cyber cover is hatched: it is not final. Umbrella or Excess has no figure of its own, so it is not drawn.', attach: INSURANCE_CHART };
  if (/insur|indemn|liabil|bond/.test(t)) return {
    tools: ['Searched the facts: insurance, liability, insured (16 found)', 'Planned a table: 6 rows from 16 facts', 'Checked every figure against the facts it cites: 14 of 15 held', 'Wrote it up'],
    text: 'Here are the insurance covers the contract asks for. The $5 million cyber cover is marked not final: it comes from the call and our notes, and the RFP’s section 3.8 does not have it. One phrase was left out because no fact holds it.', attach: INSURANCE };
  if (/compet|win them|brightline|integrator|against/.test(t)) return {
    tools: ['Searched the facts: competitors, references, utility billing (12 found)', 'Planned 2 sections, 5 claims', 'Checked each claim: 4 kept, 1 left out on purpose', 'Wrote it up'],
    text: 'This is from our notes and the call, so it is marked internal. I left out Brightline’s rumoured $9M price: our notes say not to use it.', attach: COMPETITORS };
  if (/chart|graph|weight|scor|evaluat|criteri/.test(t)) return {
    tools: ['Searched the facts: evaluation criteria (5 found)', 'Looked for points or weights in them: none'],
    text: 'I can’t chart the evaluation weights: none of the 5 criteria facts states points or a percentage, so there is nothing to draw. Here they are as a list instead.', attach: EVALUATION };
  if (/action|to-?do|follow.?up|every bid|capture|owner/.test(t)) return {
    tools: ['Searched the facts: our actions (14 found)'],
    text: 'Here is what I would do. It adds a widget to the library, so tell me if this is right first.',
    plan: ['Define a widget “Open capture actions”: our own action items (ACTION facts), as a list with owners and due dates, written when first shown.', 'Save it to the library, so every bid can add it.', 'Add it to Durham’s Overview.'] };
  if (/deadline|due|submit/.test(t)) {
    const dl = sections.find((s) => s.key === 'submission')?.rows.find((r) => r.row === 'Deadline')?.text ?? '';
    return { tools: ['Read the Overview’s widgets: Submission instructions, Key dates'], text: `${dl} It is on the [[widget:submission]] card; every date is on [[widget:dates]].` };
  }
  if (/overview|widgets|cards|what.*show/.test(t)) return {
    tools: ['Read the Overview’s layout'], text: `Your Overview shows ${overview.length} widgets: ${overview.map((id) => `[[widget:${id}]]`).join(' ')}. Ask me for a summary and you can pin it there.` };
  return { tools: [], text: 'In this mock I know a few requests. Try one of the suggestions below: a summary with figures, a chart, a write-up for the writer, or a widget for every bid.' };
}

const SUGGESTIONS = [
  'Summarise the insurance requirements with amounts',
  'Chart the insurance minimums',
  'What should the writer stress against the competitors?',
  'Chart the evaluation weights',
  'Add a widget for open capture actions on every bid',
  'When is the deadline?',
];

const ACTIONS_DEF: Omit<WidgetDef, 'id' | 'origin' | 'version'> = {
  title: 'Open capture actions', about: 'Our own action items that are still open, with owner and due date when stated.',
  scope: sc(['ACTION']), shape: 'list', refresh: 'on_open', made: 'Made by the chat on Durham, at your request',
};

function Text({ text, onFocus }: { text: string; onFocus: (id: string) => void }): ReactNode {
  const w = useWidgets();
  return text.split(/(\[\[widget:[a-z0-9_]+\]\])/).map((seg, i) => {
    const m = seg.match(/^\[\[widget:([a-z0-9_]+)\]\]$/);
    if (!m) return <span key={i}>{seg}</span>;
    const d = w.def(m[1]);
    return d ? <button key={i} type="button" className={styles.ref} onClick={() => onFocus(d.id)} title="Show it on the Overview">{d.title}</button> : null;
  });
}

function AttachView({ a, update, onFocus }: { a: Attach; update: (a: Attach) => void; onFocus: (id: string) => void }) {
  const w = useWidgets();
  const onBoard = w.shown(a.draft.id);
  const pin = () => {
    w.create({ ...a.draft, made: `Pinned from the chat: “${a.draft.about}”` }, { library: false, show: true, id: a.draft.id, written: a.written });
    update({ ...a, pinned: true });
    window.setTimeout(() => onFocus(a.draft.id), 50);
  };
  const save = () => {
    if (w.def(a.draft.id)?.origin === 'bid') w.toLibrary(a.draft.id);
    else w.create({ ...a.draft, refresh: 'on_open', made: `Saved from the chat on Durham: “${a.draft.about}”` }, { library: true, show: false, id: a.draft.id, written: a.written });
    update({ ...a, saved: true });
  };
  return (
    <div className={styles.attach}>
      <div className={styles.attachHead}>
        <strong>{a.draft.title}</strong>
        <Chip tone="neutral">{shapeLabel(a.draft.shape)}</Chip>
      </div>
      <div className={styles.attachBody}><BodyView body={a.written.body} /></div>
      <div className={styles.attachFoot}><ChecksLine c={a.written.checks} /></div>
      {a.written.checks.left.length > 0 && <div className={styles.left}>Left out: {a.written.checks.left.map((l) => `${l.what} (${l.why})`).join('; ')}</div>}
      <div className={styles.actions}>
        {onBoard ? <Button variant="secondary" style="outline" onPress={() => onFocus(a.draft.id)}>On the Overview ↗</Button>
          : <Button variant="accent" onPress={pin}>Pin to Overview</Button>}
        {a.saved || w.def(a.draft.id)?.origin === 'library' ? <span className={styles.done}>✓ In the library</span>
          : <Button variant="secondary" style="outline" onPress={save}>Save to library</Button>}
      </div>
      <div className={styles.scope}>Uses {select(a.draft.scope).length} facts: {sourcesOf(select(a.draft.scope))}</div>
    </div>
  );
}

export function WidgetChat({ onClose, onFocus }: { onClose: () => void; onFocus: (id: string) => void }) {
  const w = useWidgets();
  const [msgs, setMsgs] = useState<Msg[]>(() => { try { return JSON.parse(sessionStorage.getItem(KEY) ?? '[]') as Msg[]; } catch { return []; } });
  const [draft, setDraft] = useState('');
  const log = useRef<HTMLDivElement>(null);
  useEffect(() => { sessionStorage.setItem(KEY, JSON.stringify(msgs.map((m) => ({ ...m, busy: false, shownTools: m.tools?.length })))); }, [msgs]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: 'smooth' }); }, [msgs]);
  const busy = msgs.some((m) => m.busy);

  const patch = (id: string, f: (m: Msg) => Msg) => setMsgs((all) => all.map((m) => (m.id === id ? f(m) : m)));

  /** Show the tool lines one at a time, then the answer. */
  const play = (id: string, r: Reply, after?: () => void) => {
    const n = r.tools.length;
    for (let i = 1; i <= n; i++) window.setTimeout(() => patch(id, (m) => ({ ...m, shownTools: i })), i * STEP_MS);
    window.setTimeout(() => {
      patch(id, (m) => ({
        ...m, busy: false, text: r.text, plan: r.plan ? { steps: r.plan } : undefined,
        attach: r.attach ? { draft: r.attach, written: write(asDef(r.attach)) } : undefined,
      }));
      after?.();
    }, (n + 1) * STEP_MS);
  };

  const send = (q: string) => {
    if (!q.trim() || busy) return;
    const r = reply(q, w.s.layout.cards.map((c) => c.id));
    const id = `a${Date.now()}`;
    setMsgs((all) => [...all, { id: `u${Date.now()}`, role: 'user', text: q }, { id, role: 'assistant', tools: r.tools, shownTools: 0, busy: true }]);
    setDraft('');
    play(id, r);
  };

  const approve = (m: Msg, yes: boolean) => {
    patch(m.id, (x) => ({ ...x, plan: x.plan && { ...x.plan, answer: yes ? 'yes' : 'no' } }));
    if (!yes) { setMsgs((all) => [...all, { id: `a${Date.now()}`, role: 'assistant', text: 'Fine, nothing was changed. Tell me what to do differently.' }]); return; }
    const id = `a${Date.now()}`;
    const r: Reply = { tools: ['Defined the widget: our actions, as a list (14 facts on Durham)', 'Saved it to the library', 'Added it to Durham’s Overview', 'Writing it from the facts…'],
      text: 'Done. [[widget:lib_actions]] is in the library and on Durham’s Overview. Other bids can add it from Add widget → From the library.' };
    setMsgs((all) => [...all, { id, role: 'assistant', tools: r.tools, shownTools: 0, busy: true }]);
    play(id, r, () => { w.create(ACTIONS_DEF, { library: true, show: true, id: 'lib_actions' }); window.setTimeout(() => onFocus('lib_actions'), 80); });
  };

  return (
    <aside className={styles.root} aria-label="Chat">
      <header className={styles.head}>
        <h2 className={styles.title}>Ask about this bid</h2>
        {msgs.length > 0 && <ActionButton isQuiet onPress={() => setMsgs([])}>New chat</ActionButton>}
        <ActionButton isQuiet aria-label="Close the chat" onPress={onClose}><Close /></ActionButton>
      </header>
      <div className={styles.log} role="log" ref={log}>
        {msgs.length === 0 && (
          <div className={styles.empty}>
            <p>Ask for a summary, a table or a chart. Anything I write can be pinned to the Overview or saved to the library for every bid.</p>
          </div>
        )}
        {msgs.map((m) => (
          <div key={m.id} className={`${styles.msg} ${m.role === 'user' ? styles.user : styles.bot}`}>
            {m.tools && m.tools.length > 0 && (
              <ul className={styles.tools}>
                {m.tools.slice(0, m.shownTools ?? m.tools.length).map((t, i) => <li key={i}>{t}</li>)}
              </ul>
            )}
            {m.busy && <div className={styles.dots} aria-label="Working"><span /><span /><span /></div>}
            {m.text && <p className={styles.text}><Text text={m.text} onFocus={onFocus} /></p>}
            {m.plan && (
              <div className={styles.plan}>
                <div className={styles.planTitle}>Plan</div>
                <ol className={styles.steps}>{m.plan.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
                {!m.plan.answer && (
                  <div className={styles.actions}>
                    <Button variant="accent" onPress={() => approve(m, true)}>Yes, proceed</Button>
                    <Button variant="secondary" style="outline" onPress={() => approve(m, false)}>No</Button>
                  </div>
                )}
                {m.plan.answer && <p className={styles.small}>{m.plan.answer === 'yes' ? 'Approved.' : 'Not approved.'}</p>}
              </div>
            )}
            {m.attach && <AttachView a={m.attach} update={(a) => patch(m.id, (x) => ({ ...x, attach: a }))} onFocus={onFocus} />}
          </div>
        ))}
      </div>
      <div className={styles.suggest}>
        {SUGGESTIONS.map((s) => <button key={s} type="button" className={styles.chip} onClick={() => send(s)} disabled={busy}>{s}</button>)}
      </div>
      <form className={styles.form} onSubmit={(e) => { e.preventDefault(); send(draft); }}>
        <TextField aria-label="Message" value={draft} onChange={setDraft} width="100%" placeholder="Ask for a summary, a table or a chart" />
        <Button type="submit" variant="accent" isDisabled={!draft.trim() || busy}>Send</Button>
      </form>
    </aside>
  );
}
