import { useConflicts } from '../api/conflictQueries';
import { ConflictAsk } from '../conflicts/ConflictAsk';
import { needsAnswer, needsAnswerHeading } from '../lib/conflictsView';
import { docLabels } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { QuestionDeck } from '../ui/QuestionDeck';
import styles from './NeedsAnswer.module.css';

/** "Needs your answer": every open conflict of the bid at the top of the Overview, one question card at a time (the same card the Conflicts page and
 *  the chat draw). One asked of the buyer stays on the list, tagged on its card. Not drawn when nothing is open. */
export function NeedsAnswer() {
  const bid = useCurrentBid();
  const open = needsAnswer(useConflicts(bid.bid_id).data ?? []);
  if (open.length === 0) return null;
  const labels = docLabels(bid.documents);
  return (
    <section className={styles.strip} aria-label="Needs your answer">
      <h2 className={styles.heading}>{needsAnswerHeading(open.length)}</h2>
      <QuestionDeck items={open.map((c) => ({ id: c.id, tag: 'Conflict', render: (deck) => <ConflictAsk bid={bid.bid_id} c={c} labels={labels} link deck={deck} /> }))} />
    </section>
  );
}
