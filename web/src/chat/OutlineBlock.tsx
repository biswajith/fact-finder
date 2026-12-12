// A proposal outline the chat built, from what the server stored, never from the model's own text: its sections in order with their requirement
// counts and owners, one line of counts, the questions still open (each explained, with buttons while they can be answered), the questions
// answered, the open conflicts that hold an item of it (each a link to the Conflicts page), a link that downloads the outline as Markdown and one
// to the plan.
import { Link } from 'react-router';
import { outlineFileUrl, useOutline } from '../api/chatQueries';
import { cardCounts } from '../lib/outlineView';
import { numberedTitle, partNumbers } from '../lib/outlinePageView';
import { conflictLine, conflictLink } from '../lib/outlineView';
import { useOutlineAnswering } from './outlineAnswering';
import { OutlineQuestions } from './OutlineQuestions';
import styles from './OutlineBlock.module.css';

/** The outline `outlineId` of the bid. */
export function OutlineBlock({ bid, outlineId }: { bid: string; outlineId: string }) {
  const q = useOutline(bid, outlineId);
  const answering = useOutlineAnswering();
  if (q.isPending) return <p className={styles.muted}>Loading the outline…</p>;
  if (q.data === null) return <p className={styles.muted}>This outline was cleared.</p>;
  if (!q.data) return <p className={styles.muted}>This outline is not available.</p>;
  const o = q.data;
  const numbers = partNumbers(o.parts); // the order the outline page numbers by, so "13" is the same section on both
  return (
    <figure className={styles.outline} aria-label="Proposal outline">
      <figcaption className={styles.title}>Proposal outline · {o.parts.length} {o.parts.length === 1 ? 'section' : 'sections'}</figcaption>
      {o.about && <p className={styles.about}>{o.about}</p>}
      <p className={styles.counts}>{cardCounts(o)}</p>
      <table className={styles.sections} aria-label="Sections">
        <thead><tr><th scope="col">Section</th><th scope="col">Req.</th><th scope="col">Owner</th></tr></thead>
        <tbody>
          {o.parts.map((p) => (
            <tr key={p.key}>
              <td className={styles.partTitle}>{numberedTitle(numbers[p.key] ?? 0, p.title)}</td>
              <td>{p.items}</td>
              <td className={p.owner ? undefined : styles.noOwner}>{p.owner || 'no owner'}</td>
            </tr>
          ))}
        </tbody>
      </table>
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
        <Link to={`/bids/${bid}/outline?view=plan`}>Open the plan</Link>
        <a className={styles.download} href={outlineFileUrl(bid, o.id)} download>Download outline</a>
      </div>
    </figure>
  );
}
