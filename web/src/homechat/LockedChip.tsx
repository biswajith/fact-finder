import { useBid } from '../api/queries';
import styles from './Picker.module.css';

const TIP = 'This chat is about the bid you are in';

/** The bid a bid's chat is about, above its message box: display only (a lock, no way to remove it). */
export function LockedChip({ bid }: { bid: string }) {
  const name = useBid(bid).data?.name ?? bid;
  return (
    <div className={styles.bar} role="group" aria-label="Narrative proposal in this chat">
      <span className={`${styles.chip} ${styles.locked}`} title={TIP} aria-label={`${name}, locked. ${TIP}`}>
        <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden><rect x="3" y="7" width="10" height="7" rx="2" /><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" /></svg>
        {name}
      </span>
    </div>
  );
}
