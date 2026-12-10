// A response outline the chat built, from what the server stored, never from the model's own text: the parts in order with what
// each is, one line of counts, the questions still open (each explained, with buttons while they can be answered), the questions
// answered, the open conflicts that hold an item of it (each a link to the Conflicts page), a link that downloads the outline as Markdown
// and one to the outline page.
import { Link } from 'react-router';
import { outlineFileUrl, useOutline } from '../api/chatQueries';
import { useLatestOutline } from '../api/outlineQueries';
import { subCounts } from '../lib/outlineSubs';
import { numberedTitle, partNumbers } from '../lib/outlinePageView';
import { conflictLine, conflictLink, countsLine, partNotes } from '../lib/outlineView';
import { useOutlineAnswering } from './outlineAnswering';
import { OutlineQuestions } from './OutlineQuestions';
import styles from './OutlineBlock.module.css';

/** The outline `outlineId` of the bid. */
export function OutlineBlock({ bid, outlineId }: { bid: string; outlineId: string }) {
  const q = useOutline(bid, outlineId);
  const answering = useOutlineAnswering();
  const latest = useLatestOutline(bid);
  if (q.isPending) return <p className={styles.muted}>Loading the outline…</p>;
  if (q.data === null) return <p className={styles.muted}>This outline was cleared.</p>;
  if (!q.data) return <p className={styles.muted}>This outline is not available.</p>;
  const o = q.data;
  // The sub-sections are in the plans of the outline page: the card shows them when the latest outline is this one.
  const numbers = partNumbers(o.parts); // the order the outline page numbers by, so "13" is the same part on both
  const subs = latest.data?.id === o.id ? subCounts(latest.data.parts) : {};
  return (
    <figure className={styles.outline} aria-label="Response outline">
      <figcaption className={styles.title}>Response outline</figcaption>
      {o.about && <p className={styles.about}>{o.about}</p>}
      <ol className={styles.parts} aria-label="Parts">
        {o.parts.map((p) => (
          <li key={p.key} className={styles.part}>
            <span className={styles.partTitle}>{numberedTitle(numbers[p.key] ?? 0, p.title)}</span> <span className={styles.notes}>({partNotes(p, subs[p.key]).join(' · ')})</span>
          </li>
        ))}
      </ol>
      <p className={styles.counts}>{countsLine(o.counts)}</p>
      <OutlineQuestions outlineId={o.id} questions={o.questions} answers={o.answers} answering={o.answerable ? answering : null} />
      {o.conflicts.length > 0 && (
        <section className={styles.questions} aria-label="Open conflicts">
          <h4>Open conflicts</h4>
          <ul>
            {o.conflicts.map((c) => <li key={c.id}>{conflictLine(c, o.parts)} <Link to={conflictLink(bid, c.id)}>Open in Conflicts</Link></li>)}
          </ul>
        </section>
      )}
      <div className={styles.links}>
        <a className={styles.download} href={outlineFileUrl(bid, o.id)} download>Download outline</a>
        <Link to={`/bids/${bid}/outline`}>Open the outline page</Link>
      </div>
    </figure>
  );
}
