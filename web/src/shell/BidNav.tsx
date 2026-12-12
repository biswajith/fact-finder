import { useState } from 'react';
import ChevronDown from '@spectrum-icons/workflow/ChevronDown';
import ChevronRight from '@spectrum-icons/workflow/ChevronRight';
import { NavLink } from 'react-router';
import type { Bid } from '../api/types';
import { useChanges } from '../api/changeQueries';
import { useConflicts } from '../api/conflictQueries';
import { useValues } from '../api/valueQueries';
import { isBuilt } from '../lib/bidsView';
import { navCounts, type NavCounts } from '../lib/navView';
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

/** The Developer item, folded: it opens to one link. */
function DevFold({ base }: { base: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.dev}>
      <button type="button" className={styles.devToggle} aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? <ChevronDown size="XS" /> : <ChevronRight size="XS" />}Developer
      </button>
      {open && <div className={styles.sub}><Entry item={{ to: `${base}/dev`, label: 'Run report, costs, chat log' }} enabled /></div>}
    </div>
  );
}

/** The items of the nav, with the counts that belong to them (none for a bid not yet read). */
function itemsOf(base: string, built: boolean, n: NavCounts): Item[] {
  const count = (v: number | undefined) => (built ? v : undefined);
  return [
    { to: `${base}/overview`, label: 'Overview' },
    { to: `${base}/facts`, label: 'Facts', count: count(n.facts) },
    { to: `${base}/matrix`, label: 'Compliance matrix' },
    { to: `${base}/outline`, label: 'Proposal outline' },
    { to: `${base}/conflicts`, label: 'Conflicts', count: count(n.conflicts) },
    { to: `${base}/values`, label: 'Values', count: count(n.values) },
    { to: `${base}/changes`, label: 'Changes', count: count(n.changes) },
  ];
}

/** The results pages are listed before the first read, greyed out; Documents stays after it, for an addendum. */
export function BidNav({ bid, facts }: { bid: Bid; facts?: number }) {
  const built = isBuilt(bid);
  const counts = navCounts(useConflicts(bid.bid_id, built).data, useValues(bid.bid_id, built).data, useChanges(bid.bid_id, built).data);
  const base = `/bids/${bid.bid_id}`;
  const documents: Item = { to: `${base}/intake`, label: 'Documents' };
  return (
    <nav className={styles.nav} aria-label="This bid">
      <div className={styles.bidName}>{bid.name}<div className={styles.bidSub}>{bid.customer || 'No customer set'}</div></div>
      {!built && <Entry item={{ to: base, label: 'Bid home' }} enabled />}
      {!built && <Entry item={documents} enabled />}
      {itemsOf(base, built, { ...counts, facts }).map((r) => <Entry key={r.label} item={r} enabled={built} />)}
      {built && <Entry item={documents} enabled />}
      {!built && <p className={styles.hint}>Overview, facts and conflicts appear after the first read.</p>}
      {built && <DevFold base={base} />}
    </nav>
  );
}
