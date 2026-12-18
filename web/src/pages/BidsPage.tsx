import { useCallback, useMemo, useState } from 'react';
import { AlertDialog, DialogContainer, ProgressCircle } from '@adobe/react-spectrum';
import { useSearchParams } from 'react-router';
import type { BidSummary } from '../api/types';
import { useBids, useDeleteBid, usePinBids } from '../api/queries';
import { useApprovals } from '../api/companyQueries';
import { useActingAs } from '../shell/useActingAs';
import { useHomeChat } from '../homechat/HomeChatContext';
import { askAbout, filterBids, filtersQuery, groupByDue, isFiltered, parseFilters, sortBids, type Filters } from '../lib/bidsView';
import { approvalsByBid } from '../lib/approvalsView';
import { MAX_CONTEXT } from '../lib/homeChatView';
import { InlineError } from '../ui/InlineError';
import { BidsTable } from './BidsTable';
import { BidsToolbar } from './BidsToolbar';
import { SelectionBar } from './SelectionBar';
import styles from './BidsPage.module.css';

const OWN_KEYS = ['q', 'status', 'due', 'conf', 'sort'];

/** The filters in the URL: only the list's own keys change, so `chat=1` and the like stay. */
function useFilters() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => parseFilters(params), [params]);
  const change = (next: Partial<Filters>) => {
    const q = new URLSearchParams(params);
    OWN_KEYS.forEach((k) => q.delete(k));
    filtersQuery({ ...filters, ...next }).forEach((v, k) => q.set(k, v));
    setParams(q, { replace: true });
  };
  return { filters, change };
}

/** One error box for each thing that failed. */
function Problems({ problems }: { problems: [string, Error | null][] }) {
  return <>{problems.map(([title, error]) => error && <InlineError key={title} title={title} error={error} />)}</>;
}

function EmptyList({ none, q, onClear }: { none: boolean; q: string; onClear: () => void }) {
  if (none) return <p><b>No bids yet.</b> Make the first one with New bid.</p>;
  return <><p><b>No bids match{q ? <> “{q}”</> : ''}.</b></p><p>Try a shorter search or fewer filters.</p><button type="button" onClick={onClear}>Clear filters</button></>;
}

function DeleteDialog({ bid, onDismiss, onDelete }: { bid: BidSummary | null; onDismiss: () => void; onDelete: (id: string) => void }) {
  return (
    <DialogContainer onDismiss={onDismiss}>
      {bid && (
        <AlertDialog title="Delete this bid?" variant="destructive" primaryActionLabel="Delete" cancelLabel="Keep" onPrimaryAction={() => onDelete(bid.bid_id)}>
          {bid.name}, its {bid.documents === 1 ? 'document' : `${bid.documents} documents`}, facts, changes and chat will be deleted. This cannot be undone.
        </AlertDialog>
      )}
    </DialogContainer>
  );
}

/** Every bid, for a team with many: search, filters and sort in the URL, rows grouped by when they are due, and a bar for what is ticked. */
export function BidsPage() {
  const bids = useBids();
  const { ask } = useHomeChat();
  const remove = useDeleteBid();
  const pin = usePinBids();
  const { mutate: pinMutate } = pin;
  const { filters, change } = useFilters();
  const [deleting, setDeleting] = useState<BidSummary | null>(null);
  const [sel, setSel] = useState<ReadonlySet<string>>(new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const today = useMemo(() => new Date(), []);
  const [role] = useActingAs();
  const approvals = useApprovals(role).data;
  const forYou = useMemo(() => (role === null ? null : approvals ? approvalsByBid(approvals) : 'waiting'), [role, approvals]);
  const all = useMemo(() => bids.data ?? [], [bids.data]);
  const rows = useMemo(() => sortBids(filterBids(all, filters, today), filters.sort), [all, filters, today]);
  const groups = useMemo(() => (filters.sort === 'due' ? groupByDue(rows, today) : [{ label: null, rows }]), [rows, filters.sort, today]);
  const picked = useMemo(() => rows.filter((b) => sel.has(b.bid_id)), [rows, sel]);
  const filtered = isFiltered(filters);
  const clear = () => change({ q: '', status: [], due: [], conflicts: false });
  const edit = (next: Partial<Filters>) => { setNotice(null); change(next); };

  const toggle = useCallback((id: string) => { setNotice(null); setSel((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; }); }, []);
  const onPin = useCallback((id: string, pinned: boolean) => pinMutate({ ids: [id], pinned }), [pinMutate]);
  const onAsk = useCallback((id: string) => ask([id]), [ask]);
  const askAboutPicked = () => { const r = askAbout(picked, MAX_CONTEXT); setNotice(r.notice); if (r.ids.length) ask(r.ids); };
  const allOn = rows.length > 0 && picked.length === rows.length;

  return (
    <div className={styles.wrap}>
      <BidsToolbar filters={filters} filtered={filtered} shown={rows.length} total={all.length} change={edit} clear={clear} />
      <Problems problems={[['The bid could not be deleted', remove.error], ['The bid could not be pinned', pin.error], ['The bids could not be loaded', bids.error]]} />
      {bids.isPending && <div className={styles.center}><ProgressCircle isIndeterminate aria-label="Loading the bids" /></div>}
      {bids.data && (
        <>
          <BidsTable
            groups={groups} forYou={forYou} picked={sel} today={today} allOn={allOn} some={picked.length > 0}
            empty={<EmptyList none={all.length === 0} q={filters.q.trim()} onClear={clear} />}
            onPickAll={() => { setNotice(null); setSel(allOn ? new Set() : new Set(rows.map((b) => b.bid_id))); }}
            onPick={toggle} onPin={onPin} onAsk={onAsk} onDelete={setDeleting}
          />
          <p className={styles.foot}>{rows.length} {rows.length === 1 ? 'bid' : 'bids'} shown</p>
        </>
      )}
      {picked.length > 0 && (
        <SelectionBar picked={picked} notice={notice} onAsk={askAboutPicked} onClear={() => { setSel(new Set()); setNotice(null); }} onPin={(pinned) => pinMutate({ ids: picked.map((b) => b.bid_id), pinned })} />
      )}
      <DeleteDialog bid={deleting} onDismiss={() => setDeleting(null)} onDelete={(id) => remove.mutate(id)} />
    </div>
  );
}
