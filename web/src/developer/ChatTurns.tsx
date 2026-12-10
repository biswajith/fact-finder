import { Disclosure, DisclosurePanel, DisclosureTitle } from '@adobe/react-spectrum';
import type { LogEvent } from '../api/blobs';
import type { TurnTiming } from '../api/types';
import {
  cachedShare, dollars, eventName, eventWords, failureWords, faultKinds, faultName, secondsWords, sessionTotals, stepCost, stepFailed, tokensShort, type TurnRow,
} from '../lib/devView';
import { Chip } from '../ui/Chip';
import styles from './ChatTurns.module.css';
import { StageBar } from './TimingViews';

function Tile({ label, value, sub, bad = false }: { label: string; value: string; sub?: string; bad?: boolean }) {
  return (
    <div className={styles.tile}>
      <div className={`${styles.value} ${bad ? styles.bad : ''}`}>{value}</div>
      <div className={styles.label}>{label}</div>
      {sub && <div className={styles.sub}>{sub}</div>}
    </div>
  );
}

/** The session at a glance: its questions, time, cost and tokens, and how much of the input was cached. */
export function SessionStrip({ turns }: { turns: TurnRow[] }) {
  const t = sessionTotals(turns);
  const unanswered = t.turns - t.answered;
  return (
    <div className={styles.strip} aria-label="Session totals">
      <Tile label="Questions" value={String(t.turns)} sub={unanswered ? `${unanswered} not answered` : 'all answered'} bad={unanswered > 0} />
      <Tile label="Time" value={secondsWords(t.seconds)} />
      <Tile label="Cost" value={dollars(t.cost_usd)} />
      <Tile label="Tokens in" value={tokensShort(t.input_tokens)} sub={`${cachedShare(t.cached_tokens, t.input_tokens)} cached`} />
      <Tile label="Tokens out" value={tokensShort(t.output_tokens)} />
      <Tile label="Failed steps" value={String(t.failed)} bad={t.failed > 0} />
      <Tile label="Faults" value={String(t.faults)} sub="flagged by the chat" bad={t.faults > 0} />
    </div>
  );
}

function Steps({ events, labels }: { events: LogEvent[]; labels: Map<number, string> }) {
  return (
    <ol className={styles.steps} aria-label="Steps of this question">
      {events.map((e) => (
        <li key={e.seq} className={`${styles.step} ${stepFailed(e) ? styles.failed : ''}`}>
          <span className={styles.kind}>{eventName(e)}</span>
          <span className={styles.what}>{eventWords(e, labels.get(e.seq))}</span>
          <span className={styles.cost}>{stepCost(e)}</span>
        </li>
      ))}
    </ol>
  );
}

function Head({ t, n }: { t: TurnRow; n: number }) {
  const failed = failureWords(t);
  return (
    <span className={styles.head}>
      <span className={styles.top}>
        <span className={styles.n}>{n}</span>
        <span className={styles.question}>{t.question || '(no question)'}</span>
        <span className={styles.chips}>
          {failed && <Chip tone="bad">{failed}</Chip>}
          {faultKinds(t).map((kind) => <Chip key={kind} tone="warn">{`Fault: ${faultName(kind)}`}</Chip>)}
          {t.finished ? <Chip tone="ok">Answered</Chip> : <Chip tone="warn">Not answered</Chip>}
        </span>
      </span>
      <span className={styles.facts}>
        <span><b>{secondsWords(t.seconds)}</b></span>
        <span><b>{dollars(t.cost_usd)}</b></span>
        <span>{t.llm_calls} model calls</span>
        <span>{t.tool_calls} tools</span>
        <span>{tokensShort(t.input_tokens)} in ({cachedShare(t.cached_tokens, t.input_tokens)} cached)</span>
        <span>{tokensShort(t.output_tokens)} out</span>
      </span>
    </span>
  );
}

/** One card per question, in the order asked; a card shows where its time went and opens into the steps that answered it.
 * `timings` is the server's (chat/timing.py): the stages of each turn and the plain name of each of its model calls. */
export function TurnCards({ turns, events, timings }: { turns: TurnRow[]; events: LogEvent[]; timings: TurnTiming[] }) {
  return (
    <ol className={styles.turns} aria-label="Questions of the session">
      {turns.map((t, i) => {
        const state = t.failed_llm + t.failed_tools ? styles.failedCard : t.finished ? '' : styles.openCard;
        const timing = timings.find((x) => x.turn_id === t.turn_id);
        const labels = new Map((timing?.steps ?? []).map((s) => [s.seq, s.label]));
        return (
          <li key={t.turn_id} className={`${styles.card} ${state}`}>
            <Disclosure isQuiet aria-label={t.question} UNSAFE_className={styles.disclosure}>
              <DisclosureTitle UNSAFE_className={styles.title}><Head t={t} n={i + 1} /></DisclosureTitle>
              <DisclosurePanel UNSAFE_className={styles.panel}><Steps events={events.filter((e) => e.turn_id === t.turn_id)} labels={labels} /></DisclosurePanel>
            </Disclosure>
            {timing && <div className={styles.timing}><StageBar timing={timing} /></div>}
          </li>
        );
      })}
    </ol>
  );
}
