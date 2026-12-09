import { Button } from '@adobe/react-spectrum';
import { useReopen } from '../api/conflictQueries';
import type { Conflict } from '../api/types';
import { cardsText, continueMessage, runProblem, runText, type RunText } from '../lib/conflictsView';
import { useOutlineChat } from '../outline/ChangeBox';
import { InlineError } from '../ui/InlineError';
import styles from './ConflictAsk.module.css';

/** A run that was not applied or failed: the answer can be taken back, or carried on in the chat (no "Try again"). */
function WayOut({ bid, c }: { bid: string; c: Conflict }) {
  const reopen = useReopen(bid);
  const chat = useOutlineChat();
  return (
    <>
      <div className={styles.talk}>
        <Button variant="secondary" isDisabled={reopen.isPending} onPress={() => reopen.mutate(c.id)}>Take back the answer</Button>
        <Button variant="accent" isDisabled={chat.sending || chat.noKey} onPress={() => chat.say(continueMessage(c))}>Continue in the chat</Button>
      </div>
      {reopen.error && <InlineError title="The answer was not taken back" error={reopen.error} />}
    </>
  );
}

function Steps({ run }: { run: RunText }) {
  return (
    <>
      <p className={run.tone === 'problem' ? styles.runBad : styles.runHead} role={run.tone === 'problem' ? 'alert' : 'status'}>{run.headline}</p>
      {run.lines.length > 0 && <ul className={styles.runLines}>{run.lines.map((l, i) => <li key={i}>{l}</li>)}</ul>}
    </>
  );
}

/** What the answer is doing to the bid: the run's steps while it goes, what it wrote once applied (or why it was not, with the way out),
 *  and the Overview cards being rewritten for it. Nothing for an answer that started no run and made no card stale. */
export function ConflictRun({ bid, c }: { bid: string; c: Conflict }) {
  const run = runText(c.run);
  const cards = cardsText(c);
  if (!run && !cards) return null;
  return (
    <section className={styles.run} aria-label="What the answer changed">
      {run && <Steps run={run} />}
      {cards && <p className={styles.runCards}>{cards}</p>}
      {runProblem(c.run) && <WayOut bid={bid} c={c} />}
    </section>
  );
}
