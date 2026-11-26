import { useState } from 'react';
import ChevronDown from '@spectrum-icons/workflow/ChevronDown';
import ChevronRight from '@spectrum-icons/workflow/ChevronRight';
import { NavLink } from 'react-router';
import type { Bid } from '../api/types';
import { isBuilt } from '../lib/bidsView';
import styles from './Shell.module.css';

interface Item { to: string; label: string; count?: number }

function Entry({ item, enabled }: { item: Item; enabled: boolean }) {
  if (!enabled) return <span className={styles.item} aria-disabled="true">{item.label}</span>;
  return (
    <NavLink to={item.to} end className={styles.item}>
      {item.label}
      {item.count !== undefined && <span className={styles.count}>{item.count}</span>}
    </NavLink>
  );
}

/** The results pages are listed before the first read, greyed out; Documents stays after it, for an addendum. */
export function BidNav({ bid, facts }: { bid: Bid; facts?: number }) {
  const built = isBuilt(bid);
  const [open, setOpen] = useState(false);
  const base = `/bids/${bid.bid_id}`;
  const documents: Item = { to: `${base}/intake`, label: 'Documents' };
  const results: Item[] = [
    { to: `${base}/overview`, label: 'Overview' },
    { to: `${base}/facts`, label: 'Facts', count: built ? facts : undefined },
    { to: `${base}/conflicts`, label: 'Conflicts' },
    { to: `${base}/values`, label: 'Values' },
    { to: `${base}/changes`, label: 'Changes' },
  ];
  return (
    <nav className={styles.nav} aria-label="This bid">
      <div className={styles.bidName}>{bid.name}<div className={styles.bidSub}>{bid.customer || 'No customer set'}</div></div>
      {!built && <Entry item={{ to: base, label: 'Bid home' }} enabled />}
      {!built && <Entry item={documents} enabled />}
      {results.map((r) => <Entry key={r.label} item={r} enabled={built} />)}
      {built && <Entry item={documents} enabled />}
      {!built && <p className={styles.hint}>Overview, facts and conflicts appear after the first read.</p>}
      {built && (
        <div className={styles.dev}>
          <button type="button" className={styles.devToggle} aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? <ChevronDown size="XS" /> : <ChevronRight size="XS" />}Developer
          </button>
          {open && (
            <div className={styles.sub}>
              <Entry item={{ to: `${base}/dev`, label: 'Run report, costs, chat log' }} enabled />
            </div>
          )}
        </div>
      )}
    </nav>
  );
}
