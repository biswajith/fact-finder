import { BidFrame, PlainFrame, isBuilt, type Section } from './Shell';
import { BidHomePage } from './pages/BidHomePage';
import { BidsPage } from './pages/BidsPage';
import { ChangesPage } from './pages/ChangesPage';
import { ConflictsPage } from './pages/ConflictsPage';
import { DeveloperPage } from './pages/DeveloperPage';
import { FactsPage } from './pages/FactsPage';
import { IntakePage } from './pages/IntakePage';
import { LibraryPage } from './pages/LibraryPage';
import { OverviewPage } from './pages/OverviewPage';
import { ValuesPage } from './pages/ValuesPage';
import { WidgetsPage } from './pages/WidgetsPage';
import { useRoute } from './router';
import { useEffect, type ReactElement } from 'react';

const PAGES: Record<string, { section: Section; page: () => ReactElement; bare?: boolean }> = {
  overview: { section: 'overview', page: OverviewPage },
  board: { section: 'board', page: WidgetsPage, bare: true },
  facts: { section: 'facts', page: FactsPage, bare: true },
  conflicts: { section: 'conflicts', page: ConflictsPage },
  values: { section: 'values', page: ValuesPage },
  changes: { section: 'changes', page: ChangesPage },
  dev: { section: 'dev', page: DeveloperPage },
  intake: { section: 'intake', page: IntakePage },
};

/** The routes: `/` the bids, `/bids/:bid` its home, `/library` the widget library, `/bids/:bid/(intake|overview|board|facts|conflicts|values|changes|dev)`. */
export function App() {
  const { path, go } = useRoute();
  const parts = path.split('/').filter(Boolean);
  const bidId = parts[0] === 'bids' ? parts[1] : undefined;
  const leaf = parts[2];
  const built = bidId ? isBuilt(bidId) : false;
  // A bid that has been read opens on its overview; one that has not shows its intake steps.
  const toOverview = !!bidId && !leaf && built;
  useEffect(() => { if (toOverview) go(`/bids/${bidId}/overview`, { replace: true }); }, [toOverview, bidId, go]);

  if (parts[0] === 'library') return <PlainFrame><LibraryPage /></PlainFrame>;
  if (!bidId) return <PlainFrame><BidsPage /></PlainFrame>;
  if (!leaf) return built ? null : <BidFrame bidId={bidId} active="home"><BidHomePage /></BidFrame>;
  const entry = PAGES[leaf];
  if (!entry) return <PlainFrame><BidsPage /></PlainFrame>;
  const Page = entry.page;
  return <BidFrame bidId={bidId} active={entry.section} bare={entry.bare}><Page /></BidFrame>;
}
