import type { BidSummary } from '../api/types';
import { Spark } from '../home/Spark';
import styles from './BidsPage.module.css';

/** The bar that follows the ticked bids: how many, Ask about these, Pin or Unpin, Clear; with the reason when Ask could not do all of it. */
export function SelectionBar({ picked, notice, onAsk, onPin, onClear }: { picked: BidSummary[]; notice: string | null; onAsk: () => void; onPin: (pinned: boolean) => void; onClear: () => void }) {
  const allPinned = picked.every((b) => b.pinned);
  return (
    <div className={styles.barWrap}>
      <div className={styles.bar} role="region" aria-label="Selected bids">
        <span className={styles.barCount}>{picked.length} selected</span>
        <button type="button" className={styles.barAsk} onClick={onAsk}><Spark size={12} white />Ask about these</button>
        <button type="button" onClick={() => onPin(!allPinned)}>{allPinned ? 'Unpin' : 'Pin'}</button>
        <button type="button" onClick={onClear}>Clear</button>
      </div>
      {notice && <p className={styles.notice} role="status">{notice}</p>}
    </div>
  );
}
