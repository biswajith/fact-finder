import { ProgressCircle } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useBids } from '../api/queries';
import { needsYou } from '../lib/bidsView';
import { InlineError } from '../ui/InlineError';
import { NewBidDialog } from '../pages/NewBidDialog';
import { BidCard } from './BidCard';
import { Spark } from './Spark';
import styles from './Home.module.css';

const MOST = 6;

/** The bids to look at first: pinned, then due within 30 days, then the latest changed. */
export function NeedsYou() {
  const bids = useBids();
  const rows = bids.data ?? [];
  const picks = needsYou(rows, MOST);
  return (
    <section aria-label="Needs you">
      <div className={styles.sectionHead}>
        <h2 className={styles.h2}><Spark size={16} />Needs you</h2>
        <span className={styles.by}>Pinned first, then due within 30 days, then changed lately</span>
        <span className={styles.spacer} />
        <Link to="/bids" className={styles.allLink}>All {rows.length} bids<span aria-hidden> →</span></Link>
        <NewBidDialog />
      </div>
      {bids.isError && <InlineError title="The bids could not be loaded" error={bids.error} />}
      {bids.isPending && <div className={styles.center}><ProgressCircle isIndeterminate aria-label="Loading the bids" /></div>}
      {bids.data && rows.length === 0 && <p className={styles.quiet}>No bids yet. Make the first one with New bid.</p>}
      {picks.length > 0 && <div className={styles.grid}>{picks.map(({ bid, why }) => <BidCard key={bid.bid_id} bid={bid} why={why} />)}</div>}
      {rows.length > picks.length && <p className={styles.more}>{rows.length - picks.length} more {rows.length - picks.length === 1 ? 'bid is' : 'bids are'} not shown. <Link to="/bids">Browse all {rows.length}</Link>, or ask the assistant.</p>}
    </section>
  );
}
