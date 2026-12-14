import { ProgressCircle } from '@adobe/react-spectrum';
import { Suspense } from 'react';
import { Link, Outlet, useMatch, useParams, useSearchParams } from 'react-router';
import { ChatDock } from '../chat/ChatDock';
import { ChatStreamProvider } from '../chat/ChatStreamContext';
import { useBid, useBids } from '../api/queries';
import { InlineError } from '../ui/InlineError';
import page from '../ui/Page.module.css';
import { BidNav } from './BidNav';
import { Header } from './Header';
import { useChatOpen } from './useChatOpen';
import { CurrentBid } from './useCurrentBid';
import styles from './Shell.module.css';

/** The assistant docked beside any page but Facts (which docks it itself), while the URL has `?chat=1`. */
function PageChat({ bid, open }: { bid: string; open: boolean }) {
  const [, setParams] = useSearchParams();
  const facts = useMatch('/bids/:bid/facts') !== null;
  if (facts || !open) return null;
  const close = () => setParams((p) => { const next = new URLSearchParams(p); next.delete('chat'); return next; });
  return <ChatDock bid={bid} onClose={close} />;
}

/** Whether the page lays out its own scrolling (the facts and conflicts pages: a list and the chosen one beside it), so the frame does not scroll it. */
function useLaysOutItself(): boolean {
  const section = useMatch('/bids/:bid/:section')?.params.section;
  return section === 'facts' || section === 'conflicts';
}

/** The shell of a bid: the header, the left nav, and the page the URL names. The page and the docked chat share one chat stream. */
export function BidFrame() {
  const { bid: bidId = '' } = useParams();
  const bid = useBid(bidId);
  const chatOpen = useChatOpen();
  const bare = useLaysOutItself();
  const facts = useBids().data?.find((b) => b.bid_id === bidId)?.facts;
  return (
    <div className={styles.app}>
      <Header bidId={bidId} />
      <div className={styles.body}>
        {bid.data ? <BidNav bid={bid.data} facts={facts} /> : <nav className={styles.nav} aria-label="This bid" />}
        <ChatStreamProvider bid={bidId}>
          <div className={styles.stage}>
            <main className={bare ? styles.mainBare : styles.main} id="main">
              {bid.isPending && <div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading the bid" /></div>}
              {bid.isError && (
                <div className={page.page}>
                  <InlineError title="This bid could not be opened" error={bid.error} />
                  <p><Link to="/bids">Back to bids</Link></p>
                </div>
              )}
              {bid.data && (
                <CurrentBid.Provider value={bid.data}>
                  <Suspense fallback={<div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading the page" /></div>}><Outlet /></Suspense>
                </CurrentBid.Provider>
              )}
            </main>
            {bid.data && <CurrentBid.Provider value={bid.data}><PageChat bid={bidId} open={chatOpen} /></CurrentBid.Provider>}
          </div>
        </ChatStreamProvider>
      </div>
    </div>
  );
}
