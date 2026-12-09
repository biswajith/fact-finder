// All items: one table of every item, filtered by type and status and by the nav's find box.
import { useMemo, useState } from 'react';
import type { OutlineItem } from '../api/types';
import {
  NO_FILTER, STATUSES, STATUS_LABEL, allRows, statusOf, typeName, whereLine, type Entry, type RowFilter, type Status,
} from '../lib/outlinePageView';
import { subOfItems } from '../lib/outlineSubs';
import { ConflictMark, LabelLink, PlaceLink } from './Chips';
import { useO } from './ctx';
import styles from './outline.module.css';

const TYPES: { key: OutlineItem['list']; label: string }[] = [{ key: 'requirement', label: 'Requirements' }, { key: 'gate', label: 'Pass/fail' }, { key: 'criterion', label: 'Criteria' }];
const flip = <T,>(xs: T[], v: T): T[] => (xs.includes(v) ? xs.filter((y) => y !== v) : [...xs, v]);

function Filters({ f, set, shown, total }: { f: RowFilter; set: (f: RowFilter) => void; shown: number; total: number }) {
  const { setQ } = useO();
  const active = f.types.length > 0 || f.statuses.length > 0 || f.onlyConflict || f.q !== '';
  return (
    <div className={styles.allTools}>
      <div className={styles.filterRow} role="group" aria-label="Filter by type">
        <span>Type</span>
        {TYPES.map((t) => <button key={t.key} type="button" className={styles.fchip} aria-pressed={f.types.includes(t.key)} onClick={() => set({ ...f, types: flip(f.types, t.key) })}>{t.label}</button>)}
        <button type="button" className={styles.fchip} aria-pressed={f.onlyConflict} onClick={() => set({ ...f, onlyConflict: !f.onlyConflict })}>With a conflict</button>
      </div>
      <div className={styles.filterRow} role="group" aria-label="Filter by status">
        <span>Status</span>
        {STATUSES.map((s) => <button key={s} type="button" className={styles.fchip} aria-pressed={f.statuses.includes(s)} onClick={() => set({ ...f, statuses: flip(f.statuses, s) })}>{STATUS_LABEL[s]}</button>)}
        {active && <button type="button" className={styles.linkBtn} onClick={() => { set(NO_FILTER); setQ(''); }}>Clear filters</button>}
      </div>
      <div className={styles.muted} aria-live="polite">Showing {shown} of {total} items</div>
    </div>
  );
}

/** The text of a row: clamped to two lines, all of it (and what to say) on a click. */
function TextCell({ item }: { item: OutlineItem }) {
  const [open, setOpen] = useState(false);
  return (
    <td className={styles.cellText}>
      <button type="button" className={styles.cellBtn} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of ${item.label}`} onClick={() => setOpen(!open)}>
        <span className={open ? undefined : `${styles.clamp} ${styles.clamp2}`}>{item.text}</span>
      </button>
      {item.same_as && <span className={styles.note}>same as {item.same_as}</span>}
      {open && item.say && <p className={styles.cellSay}>{item.nothing_to_write ? <b>Nothing to write. </b> : <b>What to say </b>}{item.say}</p>}
    </td>
  );
}

function MainPlace({ e }: { e: Entry }) {
  if (e.place === 'parts' || e.place === 'whole') return <PlaceLink k={e.main} label={e.item.label} />;
  if (e.place === 'group') return <PlaceLink k={e.main} label={e.item.label} />;
  return <span className={styles.muted}>{e.place === 'c-parts' && e.item.places.length > 1 ? `${e.item.places.length} places` : 'None'}</span>;
}

function Row({ e, sub }: { e: Entry; sub?: string }) {
  const { flash, o } = useO();
  const i = e.item;
  const st: Status = statusOf(e);
  const also = e.place === 'c-parts' ? i.places : e.also;
  return (
    <tr data-item={i.label} data-flash={flash === i.label}>
      <td><LabelLink label={i.label} hover={false} /></td>
      <td><span className={styles.typeBadge}>{typeName(i.list)}</span></td>
      <TextCell item={i} />
      <td><MainPlace e={e} /></td>
      <td className={styles.subCell}>{sub}</td>
      <td className={styles.alsoCell}>{also.map((k) => <PlaceLink key={k} k={k} label={i.label} />)}</td>
      <td title={whereLine(e, o)}><span className={styles.status}>{STATUS_LABEL[st]}</span>{i.reason && <span className={`${styles.cellReason} ${styles.clamp} ${styles.clamp2}`}>{i.reason}</span>}</td>
      <td><ConflictMark label={i.label} /></td>
    </tr>
  );
}

export function AllItems() {
  const { index, q, o, conflicted, numbers } = useO();
  const [filter, setFilter] = useState<RowFilter>(NO_FILTER);
  const f = { ...filter, q };
  // Where each item sits among the sub-sections of its main part; blank when that part is not split (or its plan has not arrived).
  const subOf = useMemo(() => subOfItems(o.parts, numbers), [o.parts, numbers]);
  const rows = allRows(index, conflicted, f, subOf);
  return (
    <section aria-label="All items">
      <Filters f={f} set={(x) => setFilter(x)} shown={rows.length} total={index.size} />
      <div className={styles.tableWrap}>
        <table className={styles.table} aria-label={`Items of the outline of ${o.about || 'the response'}`}>
          <thead><tr><th scope="col">Item</th><th scope="col">Type</th><th scope="col">Text</th><th scope="col">Main place</th><th scope="col">Sub-section</th><th scope="col">Also in</th><th scope="col">Status and reason</th><th scope="col">Conflicts</th></tr></thead>
          <tbody>{rows.map((e) => <Row key={e.item.label} e={e} sub={subOf.get(e.item.label)} />)}</tbody>
        </table>
        {rows.length === 0 && <p className={styles.empty}>No item matches these filters.</p>}
      </div>
    </section>
  );
}
