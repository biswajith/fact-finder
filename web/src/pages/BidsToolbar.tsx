import { BUCKETS, isView, SORTS, STATES, VIEWS, type Filters } from '../lib/bidsView';
import { FilterMenu } from './FilterMenu';
import { NewBidDialog } from './NewBidDialog';
import styles from './BidsPage.module.css';

const DUE_OPTIONS = BUCKETS.map((b) => ({ key: b, label: b }));
const Search = () => <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14" /></svg>;

interface Props {
  filters: Filters;
  filtered: boolean;
  /** The bids shown and all the bids. */
  shown: number;
  total: number;
  change: (next: Partial<Filters>) => void;
  clear: () => void;
}

/** The title with its count, the search, the saved views, the filters and the sort. */
export function BidsToolbar({ filters: f, filtered, shown, total, change, clear }: Props) {
  return (
    <>
      <div className={styles.titleRow}>
        <h1 className={styles.h1}>Bids <span className={styles.total}>{filtered ? `${shown} of ${total}` : total}</span></h1>
        <label className={styles.search}><Search /><input type="search" aria-label="Search bids" placeholder="Search by name or customer" value={f.q} onChange={(e) => change({ q: e.target.value })} /></label>
        <NewBidDialog />
      </div>
      <div className={styles.tabsRow}>
        <div className={styles.views} role="group" aria-label="Saved views">
          <span>Views</span>
          {VIEWS.map((v) => <button key={v.label} type="button" aria-pressed={isView(f, v.set)} onClick={() => change({ q: '', status: v.set.status ?? [], due: v.set.due ?? [], conflicts: v.set.conflicts ?? false })}>{v.label}</button>)}
        </div>
      </div>
      <div className={styles.filters} role="group" aria-label="Filters">
        <FilterMenu label="Status" options={STATES} value={f.status} onChange={(status) => change({ status })} />
        <FilterMenu label="Due" options={DUE_OPTIONS} value={f.due} onChange={(due) => change({ due })} />
        <button type="button" className={styles.filter} data-on={f.conflicts} aria-pressed={f.conflicts} onClick={() => change({ conflicts: !f.conflicts })}>Open conflicts</button>
        {filtered && <button type="button" className={styles.clear} onClick={clear}>Clear filters</button>}
        <span className={styles.spacer} />
        <label className={styles.sort}>Sort<select aria-label="Sort by" value={f.sort} onChange={(e) => change({ sort: SORTS.find((s) => s.key === e.target.value)?.key ?? 'due' })}>{SORTS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></label>
      </div>
    </>
  );
}
