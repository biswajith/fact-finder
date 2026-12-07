// A response outline the chat built, from what the server stored, never from the model's own text: the parts in order with what
// each is, one line of counts, the questions still open (buttons while they can be answered), the questions answered, and a link that downloads the outline as Markdown.
import { outlineFileUrl, useOutline } from '../api/chatQueries';
import { countsLine, partNotes } from '../lib/outlineView';
import { AskCard } from './AskCard';
import { useOutlineAnswering } from './outlineAnswering';
import styles from './OutlineBlock.module.css';

/** The outline `outlineId` of the bid. */
export function OutlineBlock({ bid, outlineId }: { bid: string; outlineId: string }) {
  const q = useOutline(bid, outlineId);
  const answering = useOutlineAnswering();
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
          {o.answerable && answering ? o.questions.map((x) => (
            <AskCard
              key={x.finding}
              ask={{ question: x.question, options: x.options.map((opt) => ({ id: opt.key, label: opt.label })) }}
              actions={{ live: answering.live, picked: null, onNone: answering.onNone, onPick: (opt) => answering.onPick(opt.label, { outline_id: o.id, finding: x.finding, option: opt.id }) }}
            />
          )) : (
            <ul>
              {o.questions.map((x) => (
                <li key={x.finding}>{x.question} <span className={styles.options}>({x.options.map((opt) => opt.label).join(' / ')})</span></li>
              ))}
            </ul>
          )}
        </section>
      )}
      {o.answers.length > 0 && (
        <section className={styles.questions} aria-label="Answered questions">
          <h4>Answered questions</h4>
          <ul>
            {o.answers.map((x) => <li key={x.question}>{x.question} <span className={styles.options}>{x.answer}</span></li>)}
          </ul>
        </section>
      )}
      <a className={styles.download} href={outlineFileUrl(bid, o.id)} download>Download outline</a>
    </figure>
  );
}
