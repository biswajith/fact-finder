import { useState } from 'react';
import { Button, Switch, TextField } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useAnswer, useReopen } from '../api/conflictQueries';
import type { Conflict } from '../api/types';
import { FactLink } from '../facts/FactLink';
import { conflictChoices, conflictQuestion, namedByPlace } from '../lib/needsDeck';
import { answerOf, answerState, askedTag, isOpen, leadOf, originLabel, runProblem, talkChoice, talkMessage, togglePick, wouldClash } from '../lib/conflictsView';
import { useOutlineChat } from '../outline/ChangeBox';
import { Chip, StatusChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { OTHER, QuestionCard, type QuestionLine } from '../ui/QuestionCard';
import type { DeckApi } from '../ui/QuestionDeck';
import { ConflictRun } from './ConflictRun';
import styles from './ConflictAsk.module.css';

interface Props { bid: string; c: Conflict; labels: Map<number, string>; focus?: boolean; link?: boolean; deck?: DeckApi }

/** The description: for each fact of the conflict, where it is stated (document, page), what it says and who said it. */
function Sources({ bid, c, labels }: { bid: string; c: Conflict; labels: Map<number, string> }) {
  if (c.sources.length === 0 && c.fact_ids.length === 0) return null;
  return (
    <ul className={styles.facts} aria-label="Where it is stated">
      {c.sources.length > 0
        ? c.sources.map((s) => (
          <li key={s.fact_id}>
            <FactLink bid={bid} id={s.fact_id} labels={labels} />
            <span className={styles.said}>{[s.doc_label, s.page && `page ${s.page}`].filter(Boolean).join(', ')}</span>
            {s.text && <blockquote className={styles.quote}>{s.text}</blockquote>}
            {s.said && <div className={styles.said}>{s.said}</div>}
          </li>
        ))
        : c.fact_ids.map((id) => <li key={id}><FactLink bid={bid} id={id} labels={labels} /></li>)}
    </ul>
  );
}

/** "Give several answers together": a toggle per answer (the answers that can stand together), the clash each would make, and the words that go with them. */
function Combine({ c, answer, onDone }: { c: Conflict; answer: ReturnType<typeof useAnswer>; onDone: () => void }) {
  const [picks, setPicks] = useState<number[]>([]);
  const [own, setOwn] = useState('');
  const chat = useOutlineChat();
  const state = answerState(c, picks, own);
  const send = () => answer.mutate({ id: c.id, body: { options: picks, text: own.trim() || null } }, { onSuccess: onDone });
  const talk = () => chat.say(talkMessage(c, picks, own), { conflict_choice: talkChoice(c, picks, own) });
  return (
    <>
      <ul className={styles.options} aria-label="Answers">
        {c.options.map((o, i) => {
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

/** The reason it is a conflict, and the words of each answer named by what it does ("Keep ours": the value it keeps). An answer named only by
 *  where it is stated shows its words on its own row instead. */
function aboutLines(c: Conflict): QuestionLine[] {
  const says = c.options.filter((o) => o.text && o.text !== o.label && !namedByPlace(o)).map((o) => ({ label: o.label, text: o.text }));
  return [...(leadOf(c) ? [{ label: 'Why', text: leadOf(c) }] : []), ...says];
}

/** The open conflict as a question card: one row per answer (what it changes under it), "Give several answers together" where more than one can
 *  stand together, and "Something else" for the customer's own words. Inside a deck, answering marks the card done and moves on. */
function AnswerCard({ bid, c, deck }: { bid: string; c: Conflict; deck?: DeckApi }) {
  const answer = useAnswer(bid);
  const choices = conflictChoices(c);
  const several = c.options.filter((_, i) => !c.exclusive.includes(i)).length >= 2;
  const send = (body: { options: number[]; text: string | null }, id: string) => answer.mutate({ id: c.id, body }, { onSuccess: () => deck?.choose(id) });
  return (
    <>
      <QuestionCard tag="Conflict" question={conflictQuestion(c, { internal: false, title: c.title })} about={aboutLines(c)}
        options={several ? [...choices, { id: 'combine', label: 'Give several answers together', detail: 'Pick more than one of the answers above' }] : choices}
        live={!answer.isPending} picked={deck?.picked ?? null}
        panels={{ combine: <Combine c={c} answer={answer} onDone={() => deck?.choose('combine')} /> }}
        onPick={(o) => send({ options: [Number(o.id)], text: null }, o.id)}
        onOther={(text) => send({ options: [], text }, OTHER)} />
      {answer.error && <InlineError title="The answer was not saved" error={answer.error} />}
    </>
  );
}

function Head({ c }: { c: Conflict }) {
  const tag = askedTag(c);
  return (
    <header className={styles.head}>
      <Chip tone="info" title={c.meaning}>{originLabel(c.origin)}</Chip>
      <StatusChip status={isOpen(c) ? 'open' : 'resolved'} />
      {tag && <Chip tone="warn" title={c.asked?.text ?? ''}>{tag}</Chip>}
    </header>
  );
}

function Resolved({ bid, c }: { bid: string; c: Conflict }) {
  const reopen = useReopen(bid);
  return (
    <>
      <p className={styles.done}>
        Resolved: {answerOf(c)}.
        {!runProblem(c.run) && <Button variant="secondary" style="outline" isDisabled={reopen.isPending} onPress={() => reopen.mutate(c.id)}>Reopen</Button>}
      </p>
      <ConflictRun bid={bid} c={c} />
      {reopen.error && <InlineError title="The answer was not taken back" error={reopen.error} />}
    </>
  );
}

/** A conflict as a question: why it is one, where each fact is stated, and the question card to answer it (inside a deck, `deck` moves it on). */
export function ConflictAsk({ bid, c, labels, focus = false, link = false, deck }: Props) {
  return (
    <article className={`${styles.card} ${focus ? styles.focus : ''}`} id={c.id} aria-label={c.title}>
      <Head c={c} />
      {!isOpen(c) && <h3 className={styles.title}>{c.title}</h3>}
      {!isOpen(c) && <p className={styles.reason}>{leadOf(c)}</p>}
      <Sources bid={bid} c={c} labels={labels} />
      {isOpen(c) ? <AnswerCard bid={bid} c={c} deck={deck} /> : <Resolved bid={bid} c={c} />}
      {link && <p className={styles.open}><Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(c.id)}`}>Open in Conflicts</Link></p>}
    </article>
  );
}
