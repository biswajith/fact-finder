import { ProgressCircle } from '@adobe/react-spectrum';
import { Link, Outlet, useMatch, useParams } from 'react-router';
import { useBid, useBids } from '../api/queries';
import { InlineError } from '../ui/InlineError';
import page from '../ui/Page.module.css';
import { BidNav } from './BidNav';
import { Header } from './Header';
import styles from './Shell.module.css';

/** The shell of a bid: the header, the left nav, and the page the URL names. */
export function BidFrame() {
  const { bid: bidId = '' } = useParams();
  const bid = useBid(bidId);
  // The facts page lays out its own scrolling (the list or fact, and the chat beside it), so the frame does not scroll it.
  const bare = useMatch('/bids/:bid/facts') !== null;
  const facts = useBids().data?.find((b) => b.bid_id === bidId)?.facts;
  return (
    <div className={styles.app}>
      <Header bidId={bidId} />
      <div className={styles.body}>
        {bid.data ? <BidNav bid={bid.data} facts={facts} /> : <nav className={styles.nav} aria-label="This bid" />}
        <main className={bare ? styles.mainBare : styles.main} id="main">
          {bid.isPending && <div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading the bid" /></div>}
          {bid.isError && (
            <div className={page.page}>
              <InlineError title="This bid could not be opened" error={bid.error} />
              <p><Link to="/">Back to bids</Link></p>
            </div>
          )}
          {bid.data && <Outlet context={bid.data} />}
        </main>
      </div>
    </div>
  );
}
