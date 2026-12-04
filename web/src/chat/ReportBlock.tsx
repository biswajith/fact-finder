import type { Report } from '../lib/chatEvents';
import { ChangeBody } from '../changes/ChangeBody';
import { opLabel } from '../lib/changesView';
import { isFactId } from '../lib/planView';
import { CiteChip } from './CiteChip';
import styles from './Chat.module.css';

/** Under a reply: what the chat changed in that turn, worded as the Changes page words it, and what its plan listed but did not change. */
export function ReportBlock({ bid, report }: { bid: string; report: Report }) {
  const { changed, not_made: notMade } = report;
  if (changed.length === 0 && notMade.length === 0) return null;
  return (
    <section className={styles.report} aria-label="What changed">
      {changed.length > 0 && (
        <>
          <h3 className={styles.reportHead}>Changed</h3>
          <ul className={styles.reportList} aria-label="Changed">
            {changed.map((c) => (
              <li key={c.id} aria-label={c.op === 'document' ? opLabel(c.op, c.fields) : `${opLabel(c.op)} ${c.fact_id ?? ''}`}>
                <span className={styles.changeWord}>{opLabel(c.op, c.fields)}</span> {c.fact_id && <CiteChip bid={bid} id={c.fact_id} />}
                <ChangeBody c={c} />
              </li>
            ))}
          </ul>
        </>
      )}
      {notMade.length > 0 && (
        <>
          <h3 className={styles.reportHead}>Not changed</h3>
          <ul className={styles.reportList} aria-label="Not changed">
            {notMade.map((x) => (
              <li key={x.id}>{x.label} {isFactId(x.id) && <CiteChip bid={bid} id={x.id} />}</li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
