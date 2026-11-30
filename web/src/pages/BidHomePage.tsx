import { Button } from '@adobe/react-spectrum';
import { Navigate, useNavigate } from 'react-router';
import { usePlan } from '../api/queries';
import { homeSteps, isBuilt } from '../lib/bidsView';
import { confirmedDocs } from '../lib/intakeView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { Chip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import styles from './BidHomePage.module.css';

/** What a bid shows before its first read: the intake steps, from the bid and the estimate the server gives. A read bid opens on its overview. */
export function BidHomePage() {
  const bid = useCurrentBid();
  const navigate = useNavigate();
  const built = isBuilt(bid);
  const plan = usePlan(bid.bid_id, 3, !built && confirmedDocs(bid).length > 0);
  if (built) return <Navigate to={`/bids/${bid.bid_id}/overview`} replace />;
  const steps = homeSteps(bid, plan.data?.total_calls ?? null);
  return (
    <div className={page.page}>
      <PageHead title={bid.name} sub={[bid.customer, bid.due && `Due ${bid.due}`].filter(Boolean).join(' · ')}>
        <Button variant="accent" onPress={() => navigate(`/bids/${bid.bid_id}/intake`)}>Continue with documents</Button>
      </PageHead>
      <div className={page.card}>
        <h2 className={styles.h}>Get this bid ready to read</h2>
        <p className={`${page.muted} ${styles.lede}`}>The facts, conflicts and values appear here once the documents have been read.</p>
        <ol className={styles.steps}>
          {steps.map((s, i) => (
            <li key={s.title} className={`${styles.step} ${styles[s.state]}`}>
              <span className={styles.dot} aria-hidden>{s.state === 'done' ? '✓' : i + 1}</span>
              <div>
                <div className={styles.title}>{s.title} {s.state === 'current' && <Chip tone="accent">Next</Chip>}</div>
                <div className={`${page.muted} ${page.small}`}>{s.line}</div>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
