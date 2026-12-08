import { useId } from 'react';
import { Button } from '@adobe/react-spectrum';
import styles from './AskCard.module.css';

/** What the card draws of a question: the words, the lines that explain it (`about`, optional, each a label and its text), and
 * the options (`detail` is optional). */
export interface Asked { question: string; about?: { label: string; text: string }[]; options: { id: string; label: string; detail?: string }[] }

/** What the chat does with a card: whether it can still be answered, the option the next message picked, and the two ways to answer. */
export interface AskActions {
  live: boolean;
  /** The id of the option the customer picked, or null when they typed an answer or none yet. */
  picked: string | null;
  onPick: (option: Asked['options'][number]) => void;
  /** "None of these": the customer writes their own answer. */
  onNone: () => void;
}

/** The question a reply ends with, the lines that explain it, one button for each option (its label, and below it its detail), and "None of these". */
export function AskCard({ ask, actions }: { ask: Asked; actions: AskActions }) {
  const id = useId();
  const { live, picked } = actions;
  return (
    <div role="group" aria-label={ask.question} className={styles.card}>
      <div className={styles.question}>{ask.question}</div>
      {ask.about && ask.about.length > 0 && (
        <dl className={styles.about}>
          {ask.about.map((a) => (
            <div key={a.label} className={styles.line}><dt>{a.label}</dt><dd>{a.text}</dd></div>
          ))}
        </dl>
      )}
      <div className={styles.options}>
        {ask.options.map((o, i) => (
          <div key={o.id} className={styles.option}>
            <Button variant="secondary" isDisabled={!live} aria-pressed={live ? undefined : o.id === picked} aria-describedby={o.detail ? `${id}-${i}` : undefined} onPress={() => actions.onPick(o)}>
              {o.label}{o.id === picked && <span className={styles.picked}>Picked</span>}
            </Button>
            {o.detail && <div id={`${id}-${i}`} className={styles.detail}>{o.detail}</div>}
          </div>
        ))}
        <div className={styles.option}>
          <Button variant="secondary" isQuiet isDisabled={!live} onPress={actions.onNone}>None of these</Button>
        </div>
      </div>
    </div>
  );
}
