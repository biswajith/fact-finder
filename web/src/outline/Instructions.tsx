// "Your instructions": the box to change the outline in words, and every instruction with what became of it and a Withdraw for those standing.
import { Button } from '@adobe/react-spectrum';
import type { OutlineInstruction } from '../api/types';
import { instructionState, withdrawMessage } from '../lib/outlinePageView';
import { ChangeBox } from './ChangeBox';
import { useO } from './ctx';
import styles from './outline.module.css';

function InstructionRow({ i }: { i: OutlineInstruction }) {
  const { chat, blocked } = useO();
  return (
    <li data-state={i.state} aria-label={i.id}>
      <div className={styles.instrTop}><b>{i.id}</b><span className={styles.instrWords}>“{i.words}”</span><em className={styles.instrState} data-state={i.state}>{instructionState(i)}</em></div>
      {i.did.length > 0 && <ul className={styles.did} aria-label="What it changed">{i.did.map((d) => <li key={d}>{d}</li>)}</ul>}
      {i.state !== 'withdrawn' && (
        <Button variant="secondary" isQuiet aria-label={`Withdraw ${i.id}`} isDisabled={blocked !== '' || chat.noKey || chat.sending} onPress={() => chat.say(withdrawMessage(i))}>Withdraw</Button>
      )}
    </li>
  );
}

export function Instructions() {
  const { o, chat, blocked, composer } = useO();
  return (
    <div aria-label="Your instructions">
      <h2 className={styles.viewTitle}>Your instructions</h2>
      <p className={styles.viewSub}>Words you gave the assistant. It follows them each time it changes the outline.</p>
      <ChangeBox key={composer.nonce} chat={chat} blocked={blocked !== ''} why={o.stale ? '' : blocked} initial={composer.text} />
      <section className={styles.instrList} aria-label="Instructions">
        {o.instructions.length === 0 && <p className={styles.muted}>No instructions yet.</p>}
        <ul>{o.instructions.map((i) => <InstructionRow key={i.id} i={i} />)}</ul>
      </section>
    </div>
  );
}
