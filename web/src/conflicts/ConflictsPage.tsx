import { useState } from 'react';
import { Item, Picker } from '@adobe/react-spectrum';
import { useSearchParams } from 'react-router';
import type { Conflict } from '../api/types';
import { useConflicts } from '../api/conflictQueries';
import { docLabels } from '../lib/factsView';
import { ORIGINS, askedOpen, filterConflicts, openCount, originCounts, pickShown, rowMeta, type StatusFilter } from '../lib/conflictsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { ConflictAsk } from './ConflictAsk';
import { useParam } from '../ui/useParam';
import styles from './ConflictsPage.module.css';

const STATUSES: StatusFilter[] = ['open', 'resolved', 'all'];

interface View { origin: string; status: StatusFilter; counts: Record<string, number>; rows: Conflict[]; shown: Conflict | undefined; choose: (id: string) => void }

/** What the URL asks for: the filters and the chosen conflict (`?id=`). Without an id, or when it is not in the rows (an answered one
 *  that left the open list), the first shows, or the row that took the place of the one shown before. */
function useView(list: Conflict[]): View {
  const [params, setParams] = useSearchParams();
  const id = params.get('id') ?? '';
  const origin = ORIGINS.find((o) => o.key === params.get('origin'))?.key ?? 'all';
  const status: StatusFilter = STATUSES.find((s) => s === params.get('status')) ?? (id ? 'all' : 'open');
  const rows = filterConflicts(list, { origin, status });
  const [lastIndex, setLastIndex] = useState(0);
  const shown = pickShown(rows, id, lastIndex);
  const at = shown ? rows.indexOf(shown) : lastIndex;
  if (at !== lastIndex) setLastIndex(at);
  // A click on a row writes the status too, so the list does not change filters under the reader.
  const choose = (cid: string) => setParams((p) => {
    const next = new URLSearchParams(p);
    next.set('id', cid);
    next.set('status', status);
    return next;
  }, { replace: true });
  return { origin, status, counts: originCounts(list, status), rows, shown, choose };
}

function Filters({ origin, status, counts }: Pick<View, 'origin' | 'status' | 'counts'>) {
  const [, setOrigin] = useParam('origin');
  const [, setStatus] = useParam('status');
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  return (
    <div className={styles.tools}>
      <Picker label="Where it came from" selectedKey={origin} onSelectionChange={(k) => setOrigin(String(k))} width="100%">
        {[<Item key="all">{`All origins (${total})`}</Item>, ...ORIGINS.map((o) => <Item key={o.key}>{`${o.label} (${counts[o.key] ?? 0})`}</Item>)]}
      </Picker>
      <Picker label="Status" selectedKey={status} onSelectionChange={(k) => setStatus(String(k))} width="100%">
        <Item key="open">Open</Item>
        <Item key="resolved">Resolved</Item>
        <Item key="all">All</Item>
      </Picker>
    </div>
  );
}

/** "Questions for the buyer (N)": how many conflicts are asked of the buyer and open, and the list of them as a file. */
function BuyerQuestions({ bid, n }: { bid: string; n: number }) {
  const file = (format: string) => `/api/bids/${encodeURIComponent(bid)}/conflicts/buyer-questions?format=${format}`;
  return (
    <div className={styles.buyer}>
      <span>{`Questions for the buyer (${n})`}</span>
      {n > 0 && (
        <>
          <a href={file('docx')} download aria-label="Download the buyer questions as Word">Word</a>
          <a href={file('csv')} download aria-label="Download the buyer questions as CSV">CSV</a>
        </>
      )}
    </div>
  );
}

function Rows({ rows, shown, choose, loaded }: Pick<View, 'rows' | 'shown' | 'choose'> & { loaded: boolean }) {
  return (
    <nav className={styles.scroll} aria-label="Conflicts">
      <ul>
        {rows.map((c) => (
          <li key={c.id}>
            <button type="button" className={styles.row} aria-current={c.id === shown?.id ? 'true' : undefined} onClick={() => choose(c.id)}>
              <span className={styles.title}>{c.title}</span>
              <span className={styles.meta}>{rowMeta(c)}</span>
            </button>
          </li>
        ))}
      </ul>
      {loaded && rows.length === 0 && <div className={styles.empty}>No conflicts match.</div>}
    </nav>
  );
}

/** Every conflict of the bid, whatever found it: a list filtered by origin and status on the left, the chosen one's card on the right. */
export function ConflictsPage() {
  const bid = useCurrentBid();
  const all = useConflicts(bid.bid_id);
  const view = useView(all.data ?? []);
  return (
    <div className={styles.page}>
      <div className={styles.nav}>
        <div className={styles.head}>
          <h1>Conflicts</h1>
          <p>{`${openCount(all.data ?? [])} open. Every place the documents disagree, in one list.`}</p>
          <Filters origin={view.origin} status={view.status} counts={view.counts} />
          <BuyerQuestions bid={bid.bid_id} n={askedOpen(all.data ?? [])} />
        </div>
        {all.isError && <div className={styles.error}><InlineError title="The conflicts could not be loaded" error={all.error} /></div>}
        <Rows rows={view.rows} shown={view.shown} choose={view.choose} loaded={Boolean(all.data)} />
      </div>
      <div className={styles.pane}>
        {view.shown && <div className={styles.detail}><ConflictAsk key={view.shown.id} bid={bid.bid_id} c={view.shown} labels={docLabels(bid.documents)} /></div>}
      </div>
    </div>
  );
}
