import type { ReactNode } from 'react';
import type { BidSummary } from '../api/types';
import type { Bucket } from '../lib/bidsView';
import { BidRow, type RowHandlers } from './BidRow';
import styles from './BidsPage.module.css';

export interface Group { label: Bucket | null; rows: BidSummary[] }

interface Props extends RowHandlers {
  groups: Group[];
  /** The "For you" column: null with no role picked (no column), 'waiting' while the approvals are not known, else the count of each bid. */
  forYou: ReadonlyMap<string, number> | 'waiting' | null;
  picked: ReadonlySet<string>;
  today: Date;
  /** The ticked state of "select all": some, all or none of the shown rows. */
  allOn: boolean;
  some: boolean;
  onPickAll: () => void;
  empty: ReactNode;
}

/** The list as an ARIA table: a header, the rows (in due windows when sorted by due) and, with none, what to do about it. */
export function BidsTable({ groups, forYou, picked, today, allOn, some, onPickAll, empty, ...handlers }: Props) {
  const shown = groups.reduce((n, g) => n + g.rows.length, 0);
  return (
    <div className={styles.table} role="table" aria-label="Bids">
      <div className={`${styles.row} ${styles.head}`} data-for-you={forYou !== null} role="row">
        <div role="columnheader" className={styles.check}>
          <input type="checkbox" checked={allOn} ref={(el) => { if (el) el.indeterminate = some && !allOn; }} aria-label="Select all shown bids" onChange={onPickAll} />
        </div>
        <div role="columnheader"><span className={styles.sr}>Pinned</span></div>
        <div role="columnheader">Bid</div><div role="columnheader">Due</div><div role="columnheader">Status</div>
        <div role="columnheader" className={styles.num}>Documents</div><div role="columnheader" className={styles.num}>Facts</div><div role="columnheader" className={styles.num}>Conflicts</div>
        {forYou !== null && <div role="columnheader" className={styles.num}>For you</div>}
        <div role="columnheader"><span className={styles.sr}>Actions</span></div>
      </div>
      {shown === 0 && <div className={styles.empty}>{empty}</div>}
      {groups.map((g) => (
        <div key={g.label ?? 'all'} role="rowgroup" aria-label={g.label ?? undefined}>
          {g.label && <div className={styles.group} aria-hidden>{g.label}<span>{g.rows.length}</span></div>}
          {g.rows.map((b) => <BidRow key={b.bid_id} bid={b} picked={picked.has(b.bid_id)} today={today} forYou={forYou === null ? undefined : forYou === 'waiting' ? null : (forYou.get(b.bid_id) ?? 0)} {...handlers} />)}
        </div>
      ))}
    </div>
  );
}
