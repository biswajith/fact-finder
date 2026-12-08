// The open and answered questions of an outline, drawn the same way on the chat's card and on the outline page.
import type { OutlineOut } from '../api/types';
import { optionOf, questionAbout } from '../lib/outlineView';
import { AskCard } from './AskCard';
import type { OutlineAnswering } from './outlineAnswering';
import styles from './OutlineBlock.module.css';

interface Props {
  outlineId: string;
  questions: OutlineOut['questions'];
  answers: OutlineOut['answers'];
  /** How to answer; null when the questions cannot be answered here or now: then they are listed with their options as words. */
  answering: OutlineAnswering | null;
  /** The level of the two headings: 4 in the card, 2 on the page. */
  level?: 2 | 4;
}

/** Each open question with a button for each option (or as words when it cannot be answered), then the questions answered. */
export function OutlineQuestions({ outlineId, questions, answers, answering, level = 4 }: Props) {
  const H = level === 2 ? 'h2' : 'h4';
  return (
    <>
      {questions.length > 0 && (
        <section className={styles.questions} aria-label="Open questions">
          <H>Open questions</H>
          {answering ? questions.map((x) => (
            <AskCard
              key={x.finding}
              ask={{ question: x.question, about: questionAbout(x), options: x.options.map(optionOf) }}
              actions={{ live: answering.live, picked: null, onNone: answering.onNone, onPick: (opt) => answering.onPick(opt.label, { outline_id: outlineId, finding: x.finding, option: opt.id }) }}
            />
          )) : (
            <ul>
              {questions.map((x) => (
                <li key={x.finding}>{x.question} <span className={styles.options}>({x.options.map((opt) => opt.label).join(' / ')})</span></li>
              ))}
            </ul>
          )}
        </section>
      )}
      {answers.length > 0 && (
        <section className={styles.questions} aria-label="Answered questions">
          <H>Answered questions</H>
          <ul>
            {answers.map((x) => <li key={x.question}>{x.question} <span className={styles.options}>{x.answer}{!x.changed && ' (left as it is)'}</span></li>)}
          </ul>
        </section>
      )}
    </>
  );
}
