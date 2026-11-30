import { useState } from 'react';
import { Button, TextArea } from '@adobe/react-spectrum';
import { planLines } from '../lib/chatBlocks';
import { splitFactTokens } from '../lib/factTokens';
import { CiteChip } from './CiteChip';
import type { Planning } from '../lib/chatEvents';
import type { PlanShown } from '../lib/planView';
import styles from './Chat.module.css';

/** A step's words, with each fact it names as a chip. */
function StepText({ bid, text }: { bid: string; text: string }) {
  return <>{splitFactTokens(text).map((seg, i) => (seg.kind === 'text' ? <span key={i}>{seg.text}</span> : <CiteChip key={i} bid={bid} id={seg.factId} />))}</>;
}

/** A plan the assistant shows before it works: numbered steps, a long list of topics as tags, what it assumed, and what it would change. */
export function PlanCard({ bid, plan }: { bid: string; plan: PlanShown }) {
  const { steps } = plan;
  return (
    <div className={styles.plan}>
      <div className={styles.planHead}>
        <span className={styles.planTitle}>Plan</span>
        <span>{steps.length} {steps.length === 1 ? 'step' : 'steps'}{plan.awaiting ? ' · waiting for your answer' : ''}</span>
      </div>
      <ol className={styles.steps}>
        {steps.map((s, i) => (
          <li key={i} className={s.done ? styles.done : undefined}>
            <StepText bid={bid} text={s.text} />
            {s.items.length > 0 && <ul className={styles.items} aria-label="Including">{s.items.map((x) => <li key={x}>{x}</li>)}</ul>}
          </li>
        ))}
      </ol>
      {plan.assumed && <p className={styles.assumed}>I am assuming: {plan.assumed}</p>}
      {plan.changes > 0 && <p className={styles.small}>It would change {plan.changes} {plan.changes === 1 ? 'record' : 'records'}.</p>}
    </div>
  );
}

/** Under a plan that waits for a yes: proceed, or say no and change the plan (or drop it). */
export function PlanReply({ planning, disabled, onSend }: { planning: Planning; disabled: boolean; onSend: (text: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => planLines(planning));
  if (!editing) {
    return (
      <div className={styles.reply} role="group" aria-label="Answer the plan">
        <Button variant="accent" isDisabled={disabled} onPress={() => onSend('Yes, go ahead.')}>Yes, proceed</Button>
        <Button variant="secondary" style="outline" isDisabled={disabled} onPress={() => setEditing(true)}>No, change the plan</Button>
      </div>
    );
  }
  return (
    <div className={styles.edit} role="group" aria-label="Change the plan">
      <TextArea label="The plan, as you want it" value={draft} onChange={setDraft} width="100%" autoFocus />
      <div className={styles.reply}>
        <Button variant="accent" isDisabled={disabled || !draft.trim()} onPress={() => onSend(`Change the plan to this, then show it to me again:\n${draft.trim()}`)}>Send the changed plan</Button>
        <Button variant="secondary" style="outline" isDisabled={disabled} onPress={() => onSend('No, cancel that plan.')}>Drop the plan</Button>
        <Button variant="secondary" isQuiet onPress={() => setEditing(false)}>Back</Button>
      </div>
    </div>
  );
}
