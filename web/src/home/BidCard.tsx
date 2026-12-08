import { Link } from 'react-router';
import type { BidSummary } from '../api/types';
import { bidLine, dueLabel } from '../lib/bidsView';
import { useHomeChat } from '../homechat/HomeChatContext';
import { Spark } from './Spark';
import styles from './Home.module.css';

const Pin = () => <svg width="11" height="11" viewBox="0 0 16 16" fill="currentColor" aria-hidden><path d="M8 1.5l2 4.2 4.5.6-3.3 3.1.8 4.5L8 11.6 4 13.9l.8-4.5L1.5 6.3 6 5.7z" /></svg>;
const Clock = () => <svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><circle cx="8" cy="8" r="6" /><path d="M8 4.5V8l2.2 1.5" /></svg>;

function Counts({ bid }: { bid: BidSummary }) {
  const conflicts = bid.open_conflicts ?? null;
  return (
    <div className={styles.counts}>
      <span><b>{bid.documents}</b> {bid.documents === 1 ? 'document' : 'documents'}</span>
      {bid.facts > 0 && <span><b>{bid.facts}</b> facts</span>}
      {conflicts !== null && <span><b>{conflicts}</b> open {conflicts === 1 ? 'conflict' : 'conflicts'}</span>}
    </div>
  );
}

function Actions({ bid }: { bid: BidSummary }) {
  const { ask } = useHomeChat();
  const reading = bid.state === 'reading';
  return (
    <div className={styles.actions}>
      <button type="button" className={styles.mini} disabled={reading} aria-label={reading ? `Ask about ${bid.name} (still being read)` : `Ask about ${bid.name}`} title={reading ? 'Still being read' : undefined} onClick={() => ask([bid.bid_id])}>{reading ? 'Still being read' : 'Ask'}</button>
      <Link to={`/bids/${bid.bid_id}`} className={`${styles.mini} ${styles.go}`} aria-label={`Open ${bid.name}`}>Open</Link>
    </div>
  );
}

/** One bid that needs you: what it is, when it is due, what the code says about it, and why it is on the page. Ask and Open show on hover or focus. */
export function BidCard({ bid, why }: { bid: BidSummary; why: string }) {
  const due = dueLabel(bid.due);
  const line = bidLine(bid);
  const reading = bid.state === 'reading' && bid.reading ? bid.reading : null;
  return (
    <article className={styles.card} aria-label={bid.name}>
      <div className={styles.why}>{why === 'Pinned' ? <Pin /> : <Clock />}{why}</div>
      <div className={styles.top}>
        <div>
          <h3 className={styles.name}><Link to={`/bids/${bid.bid_id}`}>{bid.name}</Link></h3>
          <div className={styles.cust}>{bid.customer || 'No customer set'}</div>
        </div>
        <span className={styles.due} data-tone={due.tone}>{due.text}</span>
      </div>
      {line && <div className={styles.status}><Spark size={13} />{line}</div>}
      {reading && <progress className={styles.progress} aria-label={`Reading ${bid.name}`} max={reading.of} value={reading.done} />}
      <Counts bid={bid} />
      <Actions bid={bid} />
    </article>
  );
}
