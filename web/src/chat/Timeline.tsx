import { useTimeline } from '../api/overviewQueries';
import type { TimelineRow } from '../api/blobs';
import { CiteChip } from './CiteChip';
import styles from './Markdown.module.css';

function Stop({ bid, r }: { bid: string; r: TimelineRow }) {
  return (
    <li className={styles.stop}>
      <span className={styles.when}>{r.label ? `${r.label}${r.time ? `, ${r.time}` : ''}` : ''}</span>
      <span className={styles.pip} aria-hidden />
      <span>{r.text}{r.stated_label && <span className={styles.sub}> (changed from {r.stated_label})</span>} <CiteChip bid={bid} id={r.fact_id} /></span>
    </li>
  );
}

/** The chosen facts on a date line. The dates come from the server: a fact's current keyed value when the bid team changed it, else its own text. */
export function Timeline({ bid, factIds }: { bid: string; factIds: string[] }) {
  const q = useTimeline(bid, factIds);
  if (q.isError || !q.data || q.data.length === 0) return q.isPending && factIds.length ? <div className={styles.sub}>Loading dates...</div> : null;
  const dated = q.data.filter((r) => r.date);
  const undated = q.data.filter((r) => !r.date);
  return (
    <div className={styles.timeline}>
      {dated.length > 0 && <ol className={styles.stops}>{dated.map((r) => <Stop key={r.fact_id} bid={bid} r={r} />)}</ol>}
      {undated.length > 0 && (
        <>
          <div className={styles.sub}>No fixed date</div>
          <ol className={styles.stops}>{undated.map((r) => <Stop key={r.fact_id} bid={bid} r={r} />)}</ol>
        </>
      )}
    </div>
  );
}
