import { Link } from 'react-router';
import { useCurrentBid } from '../shell/useCurrentBid';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';

/** The pages that are rebuilt in the next part of the frontend. */
export function NotYetPage({ title }: { title: string }) {
  const bid = useCurrentBid();
  return (
    <div className={page.page}>
      <PageHead title={title} sub={bid.name} />
      <div className={page.card}>
        <p>This page is being rebuilt and is not available yet.</p>
        <p><Link to={`/bids/${bid.bid_id}/intake`}>Back to the documents</Link></p>
      </div>
    </div>
  );
}
