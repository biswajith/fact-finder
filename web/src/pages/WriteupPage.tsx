// A summary the chat wrote, full width: to read, or to copy into a bid document (DECISIONS 1.17).
import { Link, useParams } from 'react-router';
import { WriteupBlock } from '../chat/WriteupBlock';
import { useCurrentBid } from '../shell/useCurrentBid';
import page from '../ui/Page.module.css';
import styles from './WriteupPage.module.css';

export function WriteupPage() {
  const bid = useCurrentBid().bid_id;
  const { writeupId = '' } = useParams();
  return (
    <div className={page.page}>
      <div className={styles.page}>
        <Link to={`/bids/${bid}/overview`}>‹ Back to the bid</Link>
        <WriteupBlock bid={bid} writeupId={writeupId} wide />
      </div>
    </div>
  );
}
