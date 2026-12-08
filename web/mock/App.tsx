import { BidFrame, HomeFrame, PlainFrame, isBuilt, type Section } from './Shell';
import { BidHomePage } from './pages/BidHomePage';
import { BidsPage } from './pages/BidsPage';
import { HomePage } from './pages/HomePage';
import { CommandPalette } from './assistant/CommandPalette';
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
import { AssistantProvider } from './assistant/AssistantContext';
import { MatrixPage } from './pages/RealAppPage';
import { OutlinePage } from './pages/OutlinePage';
import { PlannedOverviewPage } from './pages/PlannedOverviewPage';
import { useEffect, type ReactElement } from 'react';

const PAGES: Record<string, { section: Section; page: () => ReactElement; bare?: boolean; wide?: boolean }> = {
  overview: { section: 'overview', page: OverviewPage },
  planned: { section: 'planned', page: PlannedOverviewPage },
  board: { section: 'board', page: WidgetsPage, bare: true },
  facts: { section: 'facts', page: FactsPage, bare: true },
  conflicts: { section: 'conflicts', page: ConflictsPage },
  values: { section: 'values', page: ValuesPage },
  changes: { section: 'changes', page: ChangesPage },
  dev: { section: 'dev', page: DeveloperPage },
  intake: { section: 'intake', page: IntakePage },
  matrix: { section: 'matrix', page: MatrixPage },
  outline: { section: 'outline', page: OutlinePage, bare: true, wide: true },
};

/** The routes: `/` the home, `/bids` the list of bids, `/bids/:bid` its home, `/library` the widget library, `/bids/:bid/(intake|overview|board|facts|conflicts|values|changes|dev)`. */
export function App() {
  return <AssistantProvider><Routes /><CommandPalette /></AssistantProvider>;
}

function Routes() {
  const { path, go } = useRoute();
  const parts = path.split('/').filter(Boolean);
  const bidId = parts[0] === 'bids' ? parts[1] : undefined;
  const leaf = parts[2];
  const built = bidId ? isBuilt(bidId) : false;
  // A bid that has been read opens on the Overview the assistant laid out; one that has not shows its intake steps.
  const toOverview = !!bidId && !leaf && built;
  useEffect(() => { if (toOverview) go(`/bids/${bidId}/planned`, { replace: true }); }, [toOverview, bidId, go]);

  if (parts[0] === 'library') return <PlainFrame tab="library"><LibraryPage /></PlainFrame>;
  if (parts[0] === 'bids' && !bidId) return <PlainFrame tab="bids"><BidsPage /></PlainFrame>;
  if (!bidId) return <HomeFrame><HomePage /></HomeFrame>;
  if (!leaf) return built ? null : <BidFrame bidId={bidId} active="home"><BidHomePage /></BidFrame>;
  const entry = PAGES[leaf];
  if (!entry) return <HomeFrame><HomePage /></HomeFrame>;
  const Page = entry.page;
  return <BidFrame bidId={bidId} active={entry.section} bare={entry.bare} wide={entry.wide}><Page /></BidFrame>;
}
