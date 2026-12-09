import { useState } from 'react';
import { useConflicts } from '../api/conflictQueries';
import { ConflictAsk } from '../conflicts/ConflictAsk';
import { askedTag, needsAnswer, needsAnswerHeading, originLabel } from '../lib/conflictsView';
import { docLabels } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { Chip } from '../ui/Chip';
import styles from './NeedsAnswer.module.css';

/** "Needs your answer": every open conflict of the bid at the top of the Overview, each opening its ask card in place (the same card the
 *  Conflicts page and the chat draw). One asked of the buyer stays on the list, tagged. Not drawn when nothing is open. */
export function NeedsAnswer() {
  const bid = useCurrentBid();
  const open = needsAnswer(useConflicts(bid.bid_id).data ?? []);
  const [shown, setShown] = useState<string | null>(null);
  if (open.length === 0) return null;
  const labels = docLabels(bid.documents);
  return (
    <section className={styles.strip} aria-label="Needs your answer">
      <h2 className={styles.heading}>{needsAnswerHeading(open.length)}</h2>
      <ul className={styles.list}>
        {open.map((c) => (
          <li key={c.id}>
            <button type="button" className={styles.row} aria-expanded={shown === c.id} onClick={() => setShown(shown === c.id ? null : c.id)}>
              <span className={styles.title}>{c.title}</span>
              <Chip tone="info">{originLabel(c.origin)}</Chip>
              {askedTag(c) && <Chip tone="warn" title={String(c.asked?.text ?? '')}>{askedTag(c)}</Chip>}
            </button>
            {shown === c.id && <div className={styles.ask}><ConflictAsk bid={bid.bid_id} c={c} labels={labels} link /></div>}
          </li>
        ))}
      </ul>
    </section>
  );
}
