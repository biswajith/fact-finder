// The open and answered questions of an outline: on the chat's card each open question is a card of its own; the outline page's Needs you deals them in a deck.
import type { OutlineOut } from '../api/types';
import { optionOf, questionAbout } from '../lib/outlineView';
import { OTHER } from '../ui/QuestionCard';
import { AskCard } from './AskCard';
import type { OutlineAnswering } from './outlineAnswering';
import styles from './OutlineBlock.module.css';

interface Props {
  outlineId: string;
  questions: OutlineOut['questions'];
  answers: OutlineOut['answers'];
  /** How to answer; null when the questions cannot be answered here or now: then they are listed with their options as words. */
  answering: OutlineAnswering | null;
}

/** One open question as the shared card: its options answer it through `answering`, and "Something else" sends the customer's words. `picked` marks the option already chosen. */
export function OutlineQuestionCard({ outlineId, q, answering, picked = null, onChosen }: { outlineId: string; q: Props['questions'][number]; answering: OutlineAnswering; picked?: string | null; onChosen?: (optionId: string) => void }) {
  return (
    <AskCard
      ask={{ question: q.question, about: questionAbout(q), options: q.options.map(optionOf) }}
      actions={{
        live: answering.live, picked,
        onOther: (text) => { answering.onOther(text); onChosen?.(OTHER); },
        onPick: (opt) => { answering.onPick(opt.label, { outline_id: outlineId, finding: q.finding, option: opt.id }); onChosen?.(opt.id); },
      }}
    />
  );
}

/** The questions answered, each with its answer. */
export function AnsweredQuestions({ answers, level = 4 }: { answers: Props['answers']; level?: 2 | 4 }) {
  const H = level === 2 ? 'h2' : 'h4';
  if (answers.length === 0) return null;
  return (
    <section className={styles.questions} aria-label="Answered questions">
      <H>Answered questions</H>
      <ul>
        {answers.map((x) => <li key={x.question}>{x.question} <span className={styles.options}>{x.answer}{!x.changed && ' (left as it is)'}</span></li>)}
      </ul>
    </section>
  );
}

/** Each open question as a card with its options (or as words when it cannot be answered), then the questions answered. */
export function OutlineQuestions({ outlineId, questions, answers, answering }: Omit<Props, 'level'>) {
  return (
    <>
      {questions.length > 0 && (
        <section className={styles.questions} aria-label="Open questions">
          <h4>Open questions</h4>
          {answering ? questions.map((x) => (
            <OutlineQuestionCard key={x.finding} outlineId={outlineId} q={x} answering={answering} />
          )) : (
            <ul>
              {questions.map((x) => (
                <li key={x.finding}>{x.question} <span className={styles.options}>({x.options.map((opt) => opt.label).join(' / ')})</span></li>
              ))}
            </ul>
          )}
        </section>
      )}
      <AnsweredQuestions answers={answers} />
    </>
  );
}
