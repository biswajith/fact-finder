import { Navigate, Route, Routes } from 'react-router';
import { BidFrame } from './shell/BidFrame';
import { PlainFrame } from './shell/PlainFrame';
import { BidHomePage } from './pages/BidHomePage';
import { BidsPage } from './pages/BidsPage';
import { HomePage } from './home/HomePage';
import { ChangesPage } from './changes/ChangesPage';
import { OverviewPage } from './overview/OverviewPage';
import { ValuesPage } from './values/ValuesPage';
import { DeveloperPage } from './developer/DeveloperPage';
import { ConflictsPage } from './conflicts/ConflictsPage';
import { FactsPage } from './facts/FactsPage';
import { IntakePage } from './intake/IntakePage';
import { MatrixPage } from './matrix/MatrixPage';
import { OutlinePage } from './outline/OutlinePage';
import { WriteupPage } from './pages/WriteupPage';

/** The URL scheme: `/` home, `/bids` the list of bids, `/bids/:bid` its home, `/bids/:bid/(intake|overview|facts|matrix|outline|conflicts|values|changes|dev)`.
 *  `?fact=f_...` on the facts page opens a fact. */
export function App() {
  return (
    <Routes>
      <Route element={<PlainFrame />}>
        <Route index element={<HomePage />} />
        <Route path="bids" element={<BidsPage />} />
      </Route>
      <Route path="bids/:bid" element={<BidFrame />}>
        <Route index element={<BidHomePage />} />
        <Route path="intake" element={<IntakePage />} />
        <Route path="overview" element={<OverviewPage />} />
        <Route path="facts" element={<FactsPage />} />
        <Route path="matrix" element={<MatrixPage />} />
        <Route path="outline" element={<OutlinePage />} />
        <Route path="conflicts" element={<ConflictsPage />} />
        <Route path="values" element={<ValuesPage />} />
        <Route path="changes" element={<ChangesPage />} />
        <Route path="dev" element={<DeveloperPage />} />
        <Route path="summaries/:writeupId" element={<WriteupPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
