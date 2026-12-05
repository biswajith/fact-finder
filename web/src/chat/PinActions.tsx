// Under a write-up, chart or table the chat made: pin it to the Overview, or keep it in the library for every bid
// (docs/overview-widgets-proposal.md). Once pinned, it says so and links to the Overview instead.
import { Link } from 'react-router';
import type { Widget } from '../api/types';
import { usePin, useToLibrary, useWidgets } from '../api/widgetQueries';
import { pinnedFrom } from '../lib/widgetsView';
import { InlineError } from '../ui/InlineError';
import styles from './PinActions.module.css';

/** What a chat block names: the write-up, chart or table it shows. */
type Stored = { writeup_id: string } | { chart_id: string } | { table_id: string };

const storedId = (s: Stored): string => ('writeup_id' in s ? s.writeup_id : 'chart_id' in s ? s.chart_id : s.table_id);

function Pinned({ bid, w }: { bid: string; w: Widget }) {
  return <Link to={`/bids/${bid}/overview`}>On the Overview{w.origin === 'library' ? ' and in the library' : ''}</Link>;
}

/** Pinning, and keeping in the library (pinning first when it is not pinned yet). */
function usePinning(bid: string, stored: Stored, pinned: Widget | undefined) {
  const pin = usePin(bid);
  const toLibrary = useToLibrary(bid);
  const pinIt = () => pin.mutateAsync(stored);
  return {
    pinIt, keep: async () => toLibrary.mutate((pinned ?? (await pinIt())).id),
    busy: pin.isPending || toLibrary.isPending, error: pin.error ?? toLibrary.error,
  };
}

export function PinActions({ bid, stored }: { bid: string; stored: Stored }) {
  const widgets = useWidgets(bid);
  const pinned = pinnedFrom(widgets.data ?? [], storedId(stored));
  const { pinIt, keep, busy, error } = usePinning(bid, stored, pinned);
  if (widgets.isPending) return null;
  return (
    <span className={styles.actions}>
      {pinned ? <Pinned bid={bid} w={pinned} /> : <button type="button" className={styles.button} disabled={busy} onClick={() => void pinIt()}>Pin to Overview</button>}
      {!('chart_id' in stored) && pinned?.origin !== 'library' && (
        <button type="button" className={styles.button} disabled={busy} onClick={() => void keep()}>Save to library</button>
      )}
      {error && <InlineError title="That did not work" error={error} />}
    </span>
  );
}
