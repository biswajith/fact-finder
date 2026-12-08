import { ProgressCircle } from '@adobe/react-spectrum';
import styles from './Chat.module.css';

/** Shown until the turn ends: a spinner and what the turn is doing now, so a long wait never looks like a stopped chat. */
export function Busy({ label }: { label: string }) {
  return (
    <div className={styles.busy} role="status" aria-label="The chat is working">
      <ProgressCircle isIndeterminate size="S" aria-label="Working" />
      <span>{label}</span>
    </div>
  );
}

/** What each long tool's progress line is headed with; any other tool's line is shown as it is. */
const PROGRESS_HEADS = new Map([['outline', 'Making the outline'], ['edit_outline', 'Changing the outline']]);

/** What a long tool is doing in plain words ("Making the outline"), or undefined for a tool without one. */
export const progressHead = (name: string): string | undefined => PROGRESS_HEADS.get(name);

/** The latest line a long tool says about its work, announced politely as it changes. */
export function Progress({ progress }: { progress: { name: string; text: string } }) {
  const head = progressHead(progress.name);
  return <div className={styles.busy} role="status" aria-live="polite" aria-label="Progress">{head ? `${head}: ${progress.text}` : progress.text}</div>;
}
