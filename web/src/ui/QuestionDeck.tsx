import { useState, type ReactNode } from 'react';
import { Button } from '@adobe/react-spectrum';
import { clampIndex, currentIndex, nextTodo } from '../lib/questionDeck';
import styles from './QuestionDeck.module.css';

/** What a card of the deck is given: the option picked there so far (for the card's `picked`), and `choose`, which records the pick, marks the card done and moves on. */
export interface DeckApi { picked: string | null; choose: (optionId: string | null) => void }

export interface DeckItem {
  id: string;
  /** The short word on the step marker and the card ("Question"). */
  tag: string;
  render: (api: DeckApi) => ReactNode;
}

interface Props {
  items: DeckItem[];
  /** What the deck says at its end, and an optional button there. */
  done?: { label: string; onPress: () => void };
}

/** Many questions, one at a time: step markers and a count above, Back and Skip below, and a short end when all have been through. Questions may vanish
 *  while it is open (answered elsewhere); the deck then stays on the same one, or on the place it was. */
export function QuestionDeck({ items, done }: Props) {
  const ids = items.map((x) => x.id);
  const [cur, setCur] = useState<{ id: string | null; at: number }>({ id: ids[0] ?? null, at: 0 });
  const [end, setEnd] = useState<number | null>(null); // how many there were when the last was done; null while going on
  const finished = end !== null;
  const [picks, setPicks] = useState<Record<string, string | null>>({});
  const finishedIds = new Set(Object.keys(picks));
  const at = currentIndex(ids, cur.id, cur.at);
  const go = (i: number) => { const k = clampIndex(i, items.length); setEnd(null); setCur({ id: ids[k] ?? null, at: k }); };
  const advance = (marked: ReadonlySet<string>) => {
    const next = nextTodo(ids, marked, at);
    if (next < 0) setEnd(items.length); else go(next);
  };
  if (items.length === 0) return end !== null ? <Finished n={end} done={done} /> : null;
  const item = items[at];
  const choose = (optionId: string | null) => {
    setPicks({ ...picks, [item.id]: optionId });
    advance(new Set([...finishedIds, item.id]));
  };
  return (
    <div className={styles.deck}>
      <div className={styles.top}>
        <ol className={styles.steps} aria-label="Questions">
          {items.map((x, i) => (
            <li key={x.id}>
              <button type="button" className={styles.step} data-on={(!finished && i === at) || undefined} data-done={finishedIds.has(x.id) || undefined}
                aria-label={`Go to question ${i + 1}: ${x.tag}`} aria-current={!finished && i === at ? 'step' : undefined} onClick={() => go(i)}>
                {finishedIds.has(x.id) ? '✓' : ''}
              </button>
            </li>
          ))}
        </ol>
        {!finished && <span className={styles.count} aria-live="polite">{at + 1} of {items.length}</span>}
      </div>
      {finished ? <Finished n={end} done={done} /> : (
        <>
          <div key={item.id}>{item.render({ picked: picks[item.id] ?? null, choose })}</div>
          <div className={styles.nav}>
            <Button variant="secondary" isDisabled={at === 0} onPress={() => go(at - 1)}>Back</Button>
            <Button variant="secondary" onPress={() => advance(finishedIds)}>Skip</Button>
          </div>
        </>
      )}
    </div>
  );
}

function Finished({ n, done }: { n: number; done: Props['done'] }) {
  return (
    <div className={styles.end} role="status">
      <p>You&apos;ve been through all {n}.</p>
      {done && <Button variant="accent" onPress={done.onPress}>{done.label}</Button>}
    </div>
  );
}
