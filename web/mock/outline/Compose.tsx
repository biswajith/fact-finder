import { useEffect, useRef, useState } from 'react';
import { ToastQueue } from '@adobe/react-spectrum';
import { Spark } from '../assistant/ai';
import { useO } from './ctx';
import { page, type Instruction } from './data';
import s from './outline.module.css';

const STATE: Record<Instruction['state'], string> = { applied: 'Applied', not_applied: 'Not applied', withdrawn: 'Withdrawn' };

/** MOCK: which parts a change in words touches. The open part, and for a merge or a split its neighbour; with no part open, the two staffing parts. */
function partsFor(words: string, open: string | null): string[] {
  const keys = page.parts.map((p) => p.key);
  if (!open) return ['S15', 'S16'];
  if (!/merge|combine|split|join|staff/i.test(words)) return [open];
  const at = keys.indexOf(open);
  return [open, keys[at + 1] ?? keys[at - 1]];
}

/** Change the outline in words: type, read the plan, say yes. */
export function Compose({ initial = '', onDone }: { initial?: string; onDone?: () => void }) {
  const { addInstruction, view, replay } = useO();
  const [text, setText] = useState(initial);
  const [plan, setPlan] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => { field.current?.focus(); const n = initial.length; field.current?.setSelectionRange(n, n); }, [initial]);
  const submit = () => { const t = text.trim(); if (t) setPlan(t); };
  const yes = () => {
    const words = plan!;
    setPlan(null); setText('');
    addInstruction(words);
    replay.partial(partsFor(words, view.t === 'part' ? view.key : null));
    onDone?.();
  };
  return (
    <div className={s.compose}>
      <form className={s.composer} onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <Spark size={16} />
        <input ref={field} value={text} onChange={(e) => setText(e.target.value)} placeholder="Change the outline in words, e.g. “merge the two staffing parts”" aria-label="Change the outline in words" />
        <button type="submit" className={s.send} disabled={!text.trim()} aria-label="Send">Change</button>
        {onDone && <button type="button" className={s.linkBtn} onClick={onDone} aria-label="Close">Close</button>}
      </form>
      {plan && (
        <div className={s.planCard} role="group" aria-label="The plan">
          <div className={s.planHead}><Spark size={14} /><b>Here is what I would do</b></div>
          <p>Follow your words: <i>“{plan}”</i></p>
          <p className={s.muted}>I make the outline again with this instruction. Every item keeps a place or a reason. Items you moved by hand stay where they are.</p>
          <div className={s.qBtns}><button type="button" className={s.yes} onClick={yes}>Yes, change it</button><button type="button" className={s.opt} onClick={() => setPlan(null)}>No</button></div>
        </div>
      )}
    </div>
  );
}

/** The "Your instructions" view: the box to change the outline in words, then every instruction with its state. */
export function Instructions() {
  const { instructions, withdraw } = useO();
  return (
    <div aria-label="Your instructions">
      <h2 className={s.viewTitle}>Your instructions</h2>
      <p className={s.viewSub}>Words you gave the assistant. It follows them each time it makes the outline again.</p>
      <Compose />
      <section className={s.instrList} aria-label="Instructions">
        {instructions.length === 0 && <p className={s.muted}>No instructions yet.</p>}
        <ul>
          {instructions.map((i) => (
            <li key={i.id} data-state={i.state}>
              <div className={s.instrTop}><b>{i.id}</b><span className={s.instrWords}>“{i.words}”</span><em className={s.instrState} data-state={i.state}>{STATE[i.state]}</em></div>
              <p className={s.muted}>{i.state === 'applied' ? i.changed : i.state === 'not_applied' ? `Not applied: ${i.reason}.` : 'Withdrawn. The outline no longer follows it.'}</p>
              {i.state !== 'withdrawn' && <button type="button" className={s.linkBtn} onClick={() => { withdraw(i.id); ToastQueue.neutral(`Mock: ${i.id} withdrawn`, { timeout: 3000 }); }} aria-label={`Withdraw ${i.id}`}>Withdraw</button>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
