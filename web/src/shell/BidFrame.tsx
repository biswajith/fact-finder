import { ProgressCircle } from '@adobe/react-spectrum';
import { useEffect, useState } from 'react';
import { Link, Outlet, useLocation, useMatch, useNavigate, useParams, useSearchParams } from 'react-router';
import { ChatDock } from '../chat/ChatDock';
import { ChatStreamProvider } from '../chat/ChatStreamContext';
import { useBid, useBids } from '../api/queries';
import { InlineError } from '../ui/InlineError';
import page from '../ui/Page.module.css';
import { BidNav } from './BidNav';
import { Header } from './Header';
import { CurrentBid } from './useCurrentBid';
import styles from './Shell.module.css';

/**
 * Whether the assistant is open, kept across the pages of a bid. Links to other pages drop the query string, so when the
 * path changes and `chat=1` is gone, the assistant stays open (no unmount, so the unsent message survives) and `chat=1` is put
 * back, replacing the entry so Back does not bounce. Closing it changes only the query, so a close on a page stays closed.
 */
function useChatOpen() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const inUrl = new URLSearchParams(search).get('chat') === '1';
  const [last, setLast] = useState({ pathname, open: inUrl });
  const restore = !inUrl && last.open && last.pathname !== pathname;
  // What the URL said last is state, brought up to date while rendering (not in an effect), except while `chat=1` is being put back.
  if (!restore && (last.pathname !== pathname || last.open !== inUrl)) setLast({ pathname, open: inUrl });
  useEffect(() => {
    if (!restore) return;
    const params = new URLSearchParams(search);
    params.set('chat', '1');
    void navigate({ pathname, search: `?${params}` }, { replace: true });
  }, [restore, pathname, search, navigate]);
  return inUrl || restore;
}

/** The assistant docked beside any page but Facts (which docks it itself), while the URL has `?chat=1`. */
function PageChat({ bid, open }: { bid: string; open: boolean }) {
  const [, setParams] = useSearchParams();
  const facts = useMatch('/bids/:bid/facts') !== null;
  if (facts || !open) return null;
  const close = () => setParams((p) => { const next = new URLSearchParams(p); next.delete('chat'); return next; });
  return <ChatDock bid={bid} onClose={close} />;
}

/** The shell of a bid: the header, the left nav, and the page the URL names. The page and the docked chat share one chat stream. */
export function BidFrame() {
  const { bid: bidId = '' } = useParams();
  const bid = useBid(bidId);
  const chatOpen = useChatOpen();
  // The facts page lays out its own scrolling (the list or fact, and the chat beside it), so the frame does not scroll it.
  const bare = useMatch('/bids/:bid/facts') !== null;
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
                  <p><Link to="/">Back to bids</Link></p>
                </div>
              )}
              {bid.data && <CurrentBid.Provider value={bid.data}><Outlet /></CurrentBid.Provider>}
            </main>
            {bid.data && <CurrentBid.Provider value={bid.data}><PageChat bid={bidId} open={chatOpen} /></CurrentBid.Provider>}
          </div>
        </ChatStreamProvider>
      </div>
    </div>
  );
}
