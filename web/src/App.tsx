import { Navigate, Route, Routes } from 'react-router';
import { BidFrame } from './shell/BidFrame';
import { PlainFrame } from './shell/PlainFrame';
import { BidHomePage } from './pages/BidHomePage';
import { BidsPage } from './pages/BidsPage';
import { NotYetPage } from './pages/NotYetPage';
import { IntakePage } from './intake/IntakePage';

/** The URL scheme: `/` the bids, `/bids/:bid` its home, `/bids/:bid/(intake|overview|facts|conflicts|values|changes|dev)`.
 *  `?fact=f_...` on the facts page opens a fact. */
export function App() {
  return (
    <Routes>
      <Route element={<PlainFrame />}>
        <Route index element={<BidsPage />} />
      </Route>
      <Route path="bids/:bid" element={<BidFrame />}>
        <Route index element={<BidHomePage />} />
        <Route path="intake" element={<IntakePage />} />
        <Route path="overview" element={<NotYetPage title="Overview" />} />
        <Route path="facts" element={<NotYetPage title="Facts" />} />
        <Route path="conflicts" element={<NotYetPage title="Conflicts" />} />
        <Route path="values" element={<NotYetPage title="Values" />} />
        <Route path="changes" element={<NotYetPage title="Changes" />} />
        <Route path="dev" element={<NotYetPage title="Developer" />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
