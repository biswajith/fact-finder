import { Item, Picker } from '@adobe/react-spectrum';
import { Link, useNavigate } from 'react-router';
import { useBids } from '../api/queries';
import styles from './Shell.module.css';

/** The brand, and the one bid switcher. */
export function Header({ bidId }: { bidId?: string }) {
  const navigate = useNavigate();
  const bids = useBids();
  return (
    <header className={styles.header}>
      <Link to="/" className={styles.brand}><span className={styles.mark} aria-hidden>R</span>RFP Facts</Link>
      <Picker
        aria-label="Switch bid"
        isQuiet
        selectedKey={bidId ?? null}
        placeholder="Bids"
        items={bids.data ?? []}
        onSelectionChange={(k) => navigate(`/bids/${String(k)}`)}
      >
        {(b) => <Item key={b.bid_id}>{b.name}</Item>}
      </Picker>
    </header>
  );
}
