import { useState } from 'react';
import { Button, Disclosure, DisclosurePanel, DisclosureTitle, TextArea } from '@adobe/react-spectrum';
import { splitFactTokens } from '../lib/factTokens';
import { changeWord, isFactId, planLines, workLabel, type PlanShown } from '../lib/planView';
import { useConflicts } from '../api/conflictQueries';
import { CiteChip } from './CiteChip';
import type { Planning, ToolStep } from '../lib/chatEvents';
import styles from './Chat.module.css';

/** A step's words, with each fact it names as a chip. */
function StepText({ bid, text }: { bid: string; text: string }) {
  return <>{splitFactTokens(text).map((seg, i) => (seg.kind === 'text' ? <span key={i}>{seg.text}</span> : <CiteChip key={i} bid={bid} id={seg.factId} />))}</>;
}

/** The numbered steps of a plan, a long list of topics as tags, and what it assumed. */
export function Steps({ bid, plan, finished }: { bid: string; plan: PlanShown; finished?: boolean }) {
  return (
    <>
      <ol className={styles.steps}>
        {plan.steps.map((s, i) => (
          <li key={i} className={s.done ? styles.done : undefined}>
            <StepText bid={bid} text={s.text} />
            {finished && !s.done && <span className={styles.notDone}> (not done)</span>}
            {s.items.length > 0 && <ul className={styles.items} aria-label="Including">{s.items.map((x) => <li key={x}>{x}</li>)}</ul>}
          </li>
        ))}
      </ol>
      {plan.assumed && <p className={styles.assumed}>I am assuming: {plan.assumed}</p>}
    </>
  );
}

export function Tools({ tools }: { tools: ToolStep[] }) {
  if (tools.length === 0) return null;
  return (
    <ul className={styles.tools}>
      {tools.map((t, i) => <li key={i} className={t.ok ? undefined : styles.toolBad}>{t.ok ? '✓' : '✕'} {t.label}{t.ok ? '' : ' (failed)'}</li>)}
    </ul>
  );
}

/** The plan and the tools a message used, folded into one line above its answer. */
export function WorkLine({ bid, plan, tools, streaming }: { bid: string; plan: PlanShown; tools: ToolStep[]; streaming?: boolean }) {
  return (
    <Disclosure isQuiet UNSAFE_className={styles.work}>
      <DisclosureTitle>{workLabel(plan, tools, streaming)}</DisclosureTitle>
      <DisclosurePanel>
        <Steps bid={bid} plan={plan} finished={!streaming && !plan.awaiting} />
        <Tools tools={tools} />
      </DisclosurePanel>
    </Disclosure>
  );
}

/** Proceed, or say no and change the plan (or drop it). */
function PlanReply({ planning, disabled, onSend }: { planning: Planning; disabled: boolean; onSend: (text: string) => void }) {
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

/** The changes the waiting plan holds, one a line: what it would do and to which fact (as its chip), conflict or matrix row. */
function TrayChanges({ bid, changes }: { bid: string; changes: PlanShown['changes'] }) {
  const conflicts = useConflicts(bid);
  if (changes.length === 0) return null;
  return (
    <>
    <div className={styles.small}>It would change:</div>
    <ul className={styles.reportList} aria-label="It would change">
      {changes.map((c) => (
        <li key={`${c.op}-${c.id}`}>
          <span className={styles.changeWord}>{changeWord(c.op)}</span>
          {isFactId(c.id) ? <CiteChip bid={bid} id={c.id} /> : <span>{c.op === 'resolve' ? (conflicts.data?.find((x) => x.id === c.id)?.title ?? c.id) : c.id}</span>}
        </li>
      ))}
    </ul>
    </>
  );
}

/** Above the message box: the plan the assistant waits on, what it would change, and the answer to it. */
export function PlanTray({ bid, plan, planning, disabled, onSend }: { bid: string; plan: PlanShown; planning: Planning; disabled: boolean; onSend: (text: string) => void }) {
  return (
    <section className={styles.tray} aria-label="Plan waiting for your answer">
      <div className={styles.trayHead}>Plan · {plan.steps.length} {plan.steps.length === 1 ? 'step' : 'steps'}</div>
      <Steps bid={bid} plan={plan} />
      <TrayChanges bid={bid} changes={plan.changes} />
      <PlanReply planning={planning} disabled={disabled} onSend={onSend} />
    </section>
  );
}
