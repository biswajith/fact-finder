// What can be done about an open conflict, as the rows of a question card and the panels under them: the conflict's own answers that mean
// something ("Keep ours"), several answers together, "Settle it in your words", "Not a real conflict", and "Ask the buyer". The Conflicts
// card, the Overview deck, the chat and the outline's "Needs you" all draw these rows.
import { useState, type ReactNode } from 'react';
import { Button, Switch, TextArea, TextField } from '@adobe/react-spectrum';
import { useAnswer } from '../api/conflictQueries';
import type { Conflict } from '../api/types';
import { answerIndexes, answerState, askIndex, talkChoice, talkMessage, togglePick, wouldClash } from '../lib/conflictsView';
import { buyerQuestion } from '../lib/buyerQuestion';
import { useOutlineChat } from '../outline/ChangeBox';
import type { QuestionOption } from '../lib/questionCard';
import type { DeckApi } from '../ui/QuestionDeck';
import styles from './ConflictAsk.module.css';

type Answer = ReturnType<typeof useAnswer>;
interface Body { options: number[]; text: string | null; dismissed?: boolean }

/** "Give several answers together": a toggle per answer that means something, the clash each would make, and the words that go with them. */
function Combine({ c, answer, onDone }: { c: Conflict; answer: Answer; onDone: () => void }) {
  const [picks, setPicks] = useState<number[]>([]);
  const [own, setOwn] = useState('');
  const chat = useOutlineChat();
  const state = answerState(c, picks, own);
  const send = () => answer.mutate({ id: c.id, body: { options: picks, text: own.trim() || null, dismissed: false } }, { onSuccess: onDone });
  const talk = () => chat.say(talkMessage(c, picks, own), { conflict_choice: talkChoice(c, picks, own) });
  return (
    <>
      <ul className={styles.options} aria-label="Answers">
        {answerIndexes(c).map((i) => {
          const o = c.options[i];
          const clash = wouldClash(c, picks, i);
          return (
            <li key={i} className={styles.option}>
              <Switch isSelected={picks.includes(i)} isDisabled={answer.isPending} onChange={() => setPicks(togglePick(c, picks, i))}>
                <span className={styles.label}>{o.label}</span>
              </Switch>
              {o.text && o.text !== o.label && <blockquote className={styles.quote}>{o.text}</blockquote>}
              <div className={styles.effect}>{o.effect}</div>
              {clash && <div className={styles.clash}>Cannot be given with the answer picked. {clash}</div>}
            </li>
          );
        })}
      </ul>
      <div className={styles.own}>
        <TextField aria-label="Words to go with these answers" value={own} onChange={setOwn} placeholder="Words to go with them (optional)" width="100%" />
        <Button variant="primary" isDisabled={answer.isPending || !state.canAnswer} onPress={send}>Answer</Button>
      </div>
      {state.talkItThrough && (
        <div className={styles.talk}>
          <p className={styles.clash} role="status">These answers cannot be given together, so nothing is recorded. {state.clash}</p>
          <Button variant="accent" isDisabled={chat.sending || chat.noKey} onPress={talk}>Talk it through in the chat</Button>
        </div>
      )}
    </>
  );
}

interface WordsProps { label: string; placeholder?: string; initial?: string; button: string; required: boolean; pending: boolean; onSend: (text: string) => void }

/** A text area and a button: the panel under "Settle it in your words", "Not a real conflict" and "Ask the buyer". */
function Words({ label, placeholder, initial = '', button, required, pending, onSend }: WordsProps) {
  const [text, setText] = useState(initial);
  return (
    <div className={styles.words}>
      <TextArea aria-label={label} value={text} onChange={setText} placeholder={placeholder} width="100%" />
      <Button variant="accent" isDisabled={pending || (required && !text.trim())} onPress={() => onSend(text.trim())}>{button}</Button>
    </div>
  );
}

export interface AnswerRows {
  options: QuestionOption[];
  panels: Record<string, ReactNode>;
  /** False while an answer is being sent. */
  live: boolean;
  /** The row of one of the conflict's own answers was pressed: it is sent at once. The other rows open their panels. */
  onPick: (o: QuestionOption) => void;
  error: Answer['error'];
}

/** The rows and panels for an open conflict. Each action is sent as an answer; inside a deck (`deck`) a sent answer marks the card done and moves on. */
export function useAnswerRows(bid: string, c: Conflict, deck?: DeckApi): AnswerRows {
  const answer = useAnswer(bid);
  const own = answerIndexes(c);
  const ask = askIndex(c);
  const send = (body: Body, id: string) => answer.mutate({ id: c.id, body: { dismissed: false, ...body } }, { onSuccess: () => deck?.choose(id) });
  const pending = answer.isPending;
  const options: QuestionOption[] = [
    ...own.map((i) => ({ id: String(i), label: c.options[i].label, detail: c.options[i].effect || undefined })),
    ...(own.length >= 2 && c.origin !== 'policy' ? [{ id: 'combine', label: 'Give several answers together', detail: 'Pick more than one of the answers above' }] : []),
    { id: 'own', label: 'Settle it in your words', detail: c.origin === 'policy' ? 'Recorded as your answer. No fact changes.' : 'The assistant applies it to the facts' },
    { id: 'dismiss', label: 'Not a real conflict', detail: 'Close it. Nothing changes.' },
    ...(ask >= 0 && !c.asked ? [{ id: 'ask', label: 'Ask the buyer', detail: 'Add a question to the list for the buyer. It stays open until they answer.' }] : []),
  ];
  const panels: Record<string, ReactNode> = {
    combine: <Combine c={c} answer={answer} onDone={() => deck?.choose('combine')} />,
    own: <Words label="What you decided" placeholder="What did you decide? For example: the form named in the annex applies, the other page is a typing mistake" button="Settle" required pending={pending}
      onSend={(text) => send({ options: [], text }, 'own')} />,
    dismiss: <Words label="Why it is not a conflict (optional)" placeholder="Why is it not a conflict? (optional)" button="Close it" required={false} pending={pending}
      onSend={(text) => send({ options: [], text: text || null, dismissed: true }, 'dismiss')} />,
    ask: <Words label="Question for the buyer" initial={buyerQuestion(c)} button="Add to buyer questions" required pending={pending}
      onSend={(text) => send({ options: [ask], text }, 'ask')} />,
  };
  return { options, panels, live: !pending, onPick: (o) => send({ options: [Number(o.id)], text: null }, o.id), error: answer.error };
}
