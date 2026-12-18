import { memo } from 'react';
import { Link } from 'react-router';
import type { BidSummary } from '../api/types';
import { bidLine, dueText, stateLabel } from '../lib/bidsView';
import { dayText } from '../lib/dates';
import { Spark } from '../home/Spark';
import styles from './BidsPage.module.css';

const Star = ({ on }: { on: boolean }) => <svg width="15" height="15" viewBox="0 0 16 16" fill={on ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden><path d="M8 1.6l2 4.2 4.5.6-3.3 3.1.8 4.5L8 11.7 4 14l.8-4.5L1.5 6.4 6 5.8z" /></svg>;

export interface RowHandlers {
  onPick: (id: string) => void;
  onPin: (id: string, pinned: boolean) => void;
  onAsk: (id: string) => void;
  onDelete: (bid: BidSummary) => void;
}

function Name({ bid }: { bid: BidSummary }) {
  const line = bidLine(bid);
  return (
    <div role="cell" className={styles.main}>
      <div className={styles.nameLine}>
        <Link to={`/bids/${bid.bid_id}`} className={styles.name}>{bid.name}</Link>
        <span className={styles.cust}>{bid.customer || 'No customer set'}</span>
      </div>
      {line && <div className={styles.ai}><Spark size={11} />{line}</div>}
    </div>
  );
}

function Counts({ bid }: { bid: BidSummary }) {
  const conflicts = bid.open_conflicts ?? null;
  return (
    <>
      <div role="cell" className={styles.num}>{bid.documents}</div>
      <div role="cell" className={styles.num}>{bid.facts > 0 ? bid.facts : <span className={styles.dash}>-</span>}</div>
      <div role="cell" className={styles.num}>{conflicts ? <span className={styles.conf}>{conflicts}</span> : <span className={styles.dash}>{conflicts === 0 ? 0 : '-'}</span>}</div>
    </>
  );
}

/** The exceptions this bid has for the role in "Acting as": a number, or nothing while it is not known or when there are none. */
function ForYou({ count }: { count: number | null }) {
  return <div role="cell" className={styles.num}>{count ? <span className={styles.conf}>{count} to approve</span> : <span className={styles.dash} aria-hidden>{count === 0 ? '-' : ''}</span>}</div>;
}

function Actions({ bid, onAsk, onDelete }: { bid: BidSummary } & Pick<RowHandlers, 'onAsk' | 'onDelete'>) {
  const reading = bid.state === 'reading';
  return (
    <div role="cell" className={styles.actions}>
      <button type="button" disabled={reading} title={reading ? 'Still being read' : undefined} aria-label={reading ? `Ask about ${bid.name} (still being read)` : `Ask about ${bid.name}`} onClick={() => onAsk(bid.bid_id)}>Ask</button>
      <Link to={`/bids/${bid.bid_id}`} className={styles.go} aria-label={`Open ${bid.name}`}>Open</Link>
      <button type="button" className={styles.del} aria-label={`Delete ${bid.name}`} onClick={() => onDelete(bid)}>Delete</button>
    </div>
  );
}

/** One bid of the list. Memoised: a list of 50 or more is not drawn again for a change that is not this row's. */
export const BidRow = memo(function BidRow({ bid, picked, today, forYou, onPick, onPin, onAsk, onDelete }: { bid: BidSummary; picked: boolean; today: Date; forYou?: number | null } & RowHandlers) {
  const due = dueText(bid.due, today);
  return (
    <div className={styles.row} role="row" data-picked={picked} aria-label={bid.name} data-for-you={forYou !== undefined}>
      <div role="cell" className={styles.check}><input type="checkbox" checked={picked} onChange={() => onPick(bid.bid_id)} aria-label={`Select ${bid.name}`} /></div>
      <div role="cell"><button type="button" className={styles.star} data-on={bid.pinned} aria-pressed={bid.pinned} aria-label={bid.pinned ? `Unpin ${bid.name}` : `Pin ${bid.name}`} onClick={() => onPin(bid.bid_id, !bid.pinned)}><Star on={bid.pinned} /></button></div>
      <Name bid={bid} />
      <div role="cell" className={styles.due} data-tone={due.tone}>{due.text}{bid.due && <small>{dayText(bid.due)}</small>}</div>
      <div role="cell"><span className={styles.status} data-s={bid.state}>{bid.state === 'reading' && <i aria-hidden />}{stateLabel(bid.state)}</span></div>
      <Counts bid={bid} />
      {forYou !== undefined && <ForYou count={forYou} />}
      <Actions bid={bid} onAsk={onAsk} onDelete={onDelete} />
    </div>
  );
});
