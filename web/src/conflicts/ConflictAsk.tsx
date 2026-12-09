import { useState } from 'react';
import { Button, Switch, TextField } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useAnswer, useReopen } from '../api/conflictQueries';
import type { Conflict } from '../api/types';
import { FactLink } from '../facts/FactLink';
import { answerOf, answerState, askedTag, isOpen, leadOf, originLabel, runProblem, talkChoice, talkMessage, togglePick, wouldClash } from '../lib/conflictsView';
import { useOutlineChat } from '../outline/ChangeBox';
import { Chip, StatusChip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { ConflictRun } from './ConflictRun';
import styles from './ConflictAsk.module.css';

interface Props { bid: string; c: Conflict; labels: Map<number, string>; focus?: boolean; link?: boolean }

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

interface FormProps { c: Conflict; picks: number[]; busy: boolean; onPicks: (p: number[]) => void }

function Answers({ c, picks, busy, onPicks }: FormProps) {
  return (
    <ul className={styles.options} aria-label="Answers">
      {c.options.map((o, i) => {
        const clash = wouldClash(c, picks, i);
        return (
          <li key={i} className={styles.option}>
            <Switch isSelected={picks.includes(i)} isDisabled={busy} onChange={() => onPicks(togglePick(c, picks, i))}>
              <span className={styles.label}>{o.label}</span>
            </Switch>
            {o.text && o.text !== o.label && <blockquote className={styles.quote}>{o.text}</blockquote>}
            <div className={styles.effect}>{o.effect}</div>
            {clash && <div className={styles.clash}>Cannot be given with the answer picked. {clash}</div>}
          </li>
        );
      })}
    </ul>
  );
}

function AnswerForm({ bid, c }: { bid: string; c: Conflict }) {
  const answer = useAnswer(bid);
  const [picks, setPicks] = useState<number[]>([]);
  const [own, setOwn] = useState('');
  const chat = useOutlineChat();
  const state = answerState(c, picks, own);
  const send = () => answer.mutate({ id: c.id, body: { options: picks, text: own.trim() || null } });
  const talk = () => chat.say(talkMessage(c, picks, own), { conflict_choice: talkChoice(c, picks, own) });
  return (
    <>
      <Answers c={c} picks={picks} busy={answer.isPending} onPicks={setPicks} />
      <div className={styles.own}>
        <TextField aria-label="Answer in your own words" value={own} onChange={setOwn} placeholder="Or answer in your own words" width="100%" />
        <Button variant="primary" isDisabled={answer.isPending || !state.canAnswer} onPress={send}>Answer</Button>
      </div>
      {state.talkItThrough && (
        <div className={styles.talk}>
          <p className={styles.clash} role="status">These answers cannot be given together, so nothing is recorded. {state.clash}</p>
          <Button variant="accent" isDisabled={chat.sending || chat.noKey} onPress={talk}>Talk it through in the chat</Button>
        </div>
      )}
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
      {tag && <Chip tone="warn" title={String(c.asked?.text ?? '')}>{tag}</Chip>}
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

/** A conflict as a question: why it is one, where each fact is stated, and one toggle per answer with what it changes. */
export function ConflictAsk({ bid, c, labels, focus = false, link = false }: Props) {
  return (
    <article className={`${styles.card} ${focus ? styles.focus : ''}`} id={c.id} aria-labelledby={`t-${c.id}`}>
      <Head c={c} />
      <h3 id={`t-${c.id}`} className={styles.title}>{c.title}</h3>
      {c.question && c.question !== c.title && <p className={styles.question}>{c.question}</p>}
      <p className={styles.reason}>{leadOf(c)}</p>
      <Sources bid={bid} c={c} labels={labels} />
      {isOpen(c) ? <AnswerForm bid={bid} c={c} /> : <Resolved bid={bid} c={c} />}
      {link && <p className={styles.open}><Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(c.id)}`}>Open in Conflicts</Link></p>}
    </article>
  );
}
