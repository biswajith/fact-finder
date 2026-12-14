import { Link } from 'react-router';
import { useConflicts } from '../api/conflictQueries';
import { needsAnswer, needsAnswerBuyerLine, needsAnswerHeading } from '../lib/conflictsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import styles from './NeedsAnswer.module.css';

/** "Needs your answer": how many open conflicts the bid has, and a link to the Conflicts page, where they are answered. One asked of the buyer
 *  is still open, so it is counted; the line says how many are. Not drawn when nothing is open. */
export function NeedsAnswer() {
  const bid = useCurrentBid();
  const all = useConflicts(bid.bid_id).data ?? [];
  const open = needsAnswer(all);
  if (open.length === 0) return null;
  const buyer = needsAnswerBuyerLine(open);
  return (
    <section className={styles.strip} aria-label="Needs your answer">
      <h2 className={styles.heading}>{needsAnswerHeading(open.length)}</h2>
      <p className={styles.line}>
        {buyer && `${buyer} `}
        <Link to={`/bids/${bid.bid_id}/conflicts`}>Answer them on the Conflicts page <span aria-hidden="true">→</span></Link>
      </p>
    </section>
  );
}
