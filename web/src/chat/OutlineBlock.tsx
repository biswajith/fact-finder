// A response outline the chat built, from what the server stored, never from the model's own text: the parts in order with what
// each is, one line of counts, the questions still open, and a link that downloads the outline as Markdown.
import { outlineFileUrl, useOutline } from '../api/chatQueries';
import { countsLine, partNotes } from '../lib/outlineView';
import styles from './OutlineBlock.module.css';

/** The outline `outlineId` of the bid. */
export function OutlineBlock({ bid, outlineId }: { bid: string; outlineId: string }) {
  const q = useOutline(bid, outlineId);
  if (q.isPending) return <p className={styles.muted}>Loading the outline…</p>;
  if (!q.data) return <p className={styles.muted}>This outline is not available.</p>;
  const o = q.data;
  return (
    <figure className={styles.outline} aria-label="Response outline">
      <figcaption className={styles.title}>Response outline</figcaption>
      {o.about && <p className={styles.about}>{o.about}</p>}
      <ol className={styles.parts}>
        {o.parts.map((p) => (
          <li key={p.key} className={styles.part}>
            <span className={styles.partTitle}>{p.title}</span> <span className={styles.notes}>({partNotes(p).join(' · ')})</span>
          </li>
        ))}
      </ol>
      <p className={styles.counts}>{countsLine(o.counts)}</p>
      {o.questions.length > 0 && (
        <section className={styles.questions} aria-label="Open questions">
          <h4>Open questions</h4>
          <ul>
            {o.questions.map((x) => (
              <li key={x.question}>{x.question} <span className={styles.options}>({x.options.join(' / ')})</span></li>
            ))}
          </ul>
        </section>
      )}
      <a className={styles.download} href={outlineFileUrl(bid, o.id)} download>Download outline</a>
    </figure>
  );
}
