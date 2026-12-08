import { useCallback } from 'react';
import { Outlet, useSearchParams } from 'react-router';
import { HomeChatDock, HomeChatProvider } from '../homechat/HomeChatContext';
import { Header } from './Header';
import { useChatOpen } from './useChatOpen';
import styles from './Shell.module.css';

/** The shell of the pages that belong to no bid (Home, Bids): the header, the page, and the Bids-page assistant docked beside it while the URL has `?chat=1`. */
export function PlainFrame() {
  const open = useChatOpen();
  const [, setParams] = useSearchParams();
  const onOpenChange = useCallback((o: boolean) => setParams((p) => { const next = new URLSearchParams(p); if (o) next.set('chat', '1'); else next.delete('chat'); return next; }), [setParams]);
  return (
    <HomeChatProvider open={open} onOpenChange={onOpenChange}>
      <div className={styles.app}>
        <Header />
        <div className={styles.stage}>
          <main className={styles.mainPlain} id="main"><Outlet /></main>
          <HomeChatDock />
        </div>
      </div>
    </HomeChatProvider>
  );
}
