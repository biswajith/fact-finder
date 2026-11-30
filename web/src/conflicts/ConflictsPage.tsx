import { useEffect } from 'react';
import { Item, Picker } from '@adobe/react-spectrum';
import { useSearchParams } from 'react-router';
import { useConflicts } from '../api/conflictQueries';
import { docLabels } from '../lib/factsView';
import { ORIGINS, filterConflicts, openCount, originCounts, type StatusFilter } from '../lib/conflictsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { ConflictCard } from './ConflictCard';
import styles from './ConflictsPage.module.css';

const STATUSES: StatusFilter[] = ['open', 'resolved', 'all'];

/** Every conflict of the bid in one list, whatever found it, filtered by origin and status. `?id=` highlights one. */
export function ConflictsPage() {
  const bid = useCurrentBid();
  const [params, setParams] = useSearchParams();
  const all = useConflicts(bid.bid_id);
  const labels = docLabels(bid.documents);
  const focus = params.get('id') ?? '';
  const origin = ORIGINS.find((o) => o.key === params.get('origin'))?.key ?? 'all';
  const asked = params.get('status');
  const status: StatusFilter = STATUSES.find((s) => s === asked) ?? (focus ? 'all' : 'open');
  const set = (key: string, value: string) => setParams((p) => { const n = new URLSearchParams(p); n.set(key, value); return n; }, { replace: true });
  useEffect(() => { if (focus && all.data) document.getElementById(focus)?.scrollIntoView({ block: 'center' }); }, [focus, all.data]);
  const list = all.data ?? [];
  const counts = originCounts(list, status);
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  const rows = filterConflicts(list, { origin, status });
  return (
    <div className={page.page}>
      <PageHead title="Conflicts" sub={`${openCount(list)} open. Every place the documents disagree, in one list.`} />
      <div className={styles.tools}>
        <Picker label="Where it came from" selectedKey={origin} onSelectionChange={(k) => set('origin', String(k))} width="size-3000">
          {[<Item key="all">{`All origins (${total})`}</Item>, ...ORIGINS.map((o) => <Item key={o.key}>{`${o.label} (${counts[o.key] ?? 0})`}</Item>)]}
        </Picker>
        <Picker label="Status" selectedKey={status} onSelectionChange={(k) => set('status', String(k))} width="size-2000">
          <Item key="open">Open</Item>
          <Item key="resolved">Resolved</Item>
          <Item key="all">All</Item>
        </Picker>
      </div>
      {all.isError && <InlineError title="The conflicts could not be loaded" error={all.error} />}
      <div className={styles.list}>
        {rows.map((c) => <ConflictCard key={c.id} bid={bid.bid_id} c={c} labels={labels} focus={focus === c.id} />)}
        {all.data && rows.length === 0 && <div className={page.empty}>No conflicts match.</div>}
      </div>
    </div>
  );
}
