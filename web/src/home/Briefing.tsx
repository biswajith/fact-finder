import { Link } from 'react-router';
import type { BriefingRow } from '../api/types';
import { useBriefing } from '../api/queries';
import { useHomeChat } from '../homechat/HomeChatContext';
import { Spark } from './Spark';
import styles from './Home.module.css';

const LABEL: Record<BriefingRow['kind'], string> = { read: 'Review', moved: 'Review', conflicts: 'Open', due: 'Ask', reading: 'Open' };

function Row({ row }: { row: BriefingRow }) {
  const { ask } = useHomeChat();
  const label = LABEL[row.kind];
  return (
    <li className={styles.briefItem}>
      <Spark size={14} />
      <span className={styles.briefText}><b>{row.bid_name}</b>: <span className={styles.muted}>{row.text}</span></span>
      {row.kind === 'due'
        ? <button type="button" className={styles.act} aria-label={`${label} about ${row.bid_name}`} onClick={() => ask([row.bid_id])}>{label}</button>
        : <Link to={row.to} className={styles.act} aria-label={`${label} ${row.bid_name}: ${row.text}`}>{label}</Link>}
    </li>
  );
}

/** What changed since the last visit, written by code from what is stored (not by the assistant). */
export function Briefing({ since }: { since: string }) {
  const briefing = useBriefing(since);
  return (
    <section className={styles.brief} aria-label="Since your last visit">
      <div className={styles.sectionHead}>
        <h2 className={styles.h2}><Spark size={16} />Since your last visit</h2>
      </div>
      {briefing.isPending && <div aria-hidden>{[0, 1].map((i) => <div key={i} className={styles.skelRow}><div className={styles.skel} /></div>)}</div>}
      {briefing.isError && <p className={styles.quiet}>The summary could not be loaded.</p>}
      {briefing.data?.length === 0 && <p className={styles.quiet}>Nothing new since your last visit.</p>}
      {briefing.data && briefing.data.length > 0 && <ul className={styles.briefItems}>{briefing.data.map((r) => <Row key={`${r.bid_id}-${r.kind}-${r.text}`} row={r} />)}</ul>}
    </section>
  );
}
