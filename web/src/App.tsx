import { lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router';
import { BidFrame } from './shell/BidFrame';
import { PlainFrame } from './shell/PlainFrame';
import { BidHomePage } from './pages/BidHomePage';
import { BidsPage } from './pages/BidsPage';
import { HomePage } from './home/HomePage';

// The first screens (home, bids, a bid's home) load with the app; every other page loads on its first visit.
const ChangesPage = lazy(() => import('./changes/ChangesPage').then((m) => ({ default: m.ChangesPage })));
const OverviewPage = lazy(() => import('./overview/OverviewPage').then((m) => ({ default: m.OverviewPage })));
const ValuesPage = lazy(() => import('./values/ValuesPage').then((m) => ({ default: m.ValuesPage })));
const DeveloperPage = lazy(() => import('./developer/DeveloperPage').then((m) => ({ default: m.DeveloperPage })));
const CompanyRulesPage = lazy(() => import('./company/CompanyRulesPage').then((m) => ({ default: m.CompanyRulesPage })));
const ConflictsPage = lazy(() => import('./conflicts/ConflictsPage').then((m) => ({ default: m.ConflictsPage })));
const FactsPage = lazy(() => import('./facts/FactsPage').then((m) => ({ default: m.FactsPage })));
const IntakePage = lazy(() => import('./intake/IntakePage').then((m) => ({ default: m.IntakePage })));
const MatrixPage = lazy(() => import('./matrix/MatrixPage').then((m) => ({ default: m.MatrixPage })));
const OutlinePage = lazy(() => import('./outline/OutlinePage').then((m) => ({ default: m.OutlinePage })));
const WriteupPage = lazy(() => import('./pages/WriteupPage').then((m) => ({ default: m.WriteupPage })));

/** The URL scheme: `/` home, `/bids` the list of bids, `/company-rules` the company's rules (`?rule=r3` opens one), `/bids/:bid` its home, `/bids/:bid/(intake|overview|facts|matrix|outline|conflicts|values|changes|dev)`.
 *  `?fact=f_...` on the facts page opens a fact. */
export function App() {
  return (
    <Routes>
      <Route element={<PlainFrame />}>
        <Route index element={<HomePage />} />
        <Route path="bids" element={<BidsPage />} />
        <Route path="company-rules" element={<CompanyRulesPage />} />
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
