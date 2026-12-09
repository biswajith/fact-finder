import { useMemo, useState } from 'react';
import { ConflictMark, LabelChip, PlaceLink, TypeBadge } from './Chips';
import { useO } from './ctx';
import { index, page, statusOf, type Entry, type Item, type Status } from './data';
import { splitFor } from './subs';
import s from './outline.module.css';

type Key = 'label' | 'type' | 'place' | 'sub' | 'status';
const STATUSES: Status[] = ['answered', 'whole', 'sending', 'left out', 'no response', 'scored', 'not a criterion', 'not placed'];
const STATUS_LABEL: Record<Status, string> = { answered: 'Answered in a part', whole: 'Whole response', sending: 'Sending', 'left out': 'Left out', 'no response': 'Needs no response', scored: 'Scored', 'not a criterion': 'Not a criterion', 'not placed': 'Not placed' };
const natural = (a: string, b: string) => a[0].localeCompare(b[0]) || parseInt(a.slice(1), 10) - parseInt(b.slice(1), 10);
const ALL_STATIC: Entry[] = Array.from(index.values());

function Where({ e }: { e: Entry }) {
  if (e.place === 'parts') return <PlaceLink k={e.main} label={e.item.label} />;
  if (e.place === 'whole') return <PlaceLink k="whole" label={e.item.label} />;
  if (e.place === 'c-parts' || e.place === 'c-whole') return <span className={s.muted}>{e.item.places.length > 1 ? `${e.item.places.length} places` : ''}</span>;
  return <span className={s.muted}>None</span>;
}

export function AllItems() {
  const { item: open, setView, setLeftTab, q, setQ, live, liveOn, has } = useO();
  // While drafting only the items placed so far are listed, each in the part it sits in now.
  const ALL: Entry[] = useMemo(() => (liveOn ? ALL_STATIC.filter((e) => has(e.item.label)).map((e) => { const l = live.items[e.item.label]; return e.place === 'parts' && l && l.main !== e.main ? { ...e, main: l.main } : e; }) : ALL_STATIC), [liveOn, live.items, has]);
  // Where each item sits among the sub-sections of its main part ("3.1 Contract signers"); blank when that part is not split (or, while drafting, not planned yet).
  const subOf = useMemo(() => {
    const m = new Map<string, string>();
    for (const p of page.parts) {
      const sp = splitFor(live, liveOn, p);
      for (const e of sp?.whole ?? []) if (!e.also) m.set(e.item.label, 'Whole part');
      for (const x of sp?.subs ?? []) for (const e of x.entries) if (!e.also) m.set(e.item.label, `${x.no} ${x.title}`);
    }
    return m;
  }, [live, liveOn]);
  const [types, setTypes] = useState<Item['list'][]>([]);
  const [stats, setStats] = useState<Status[]>([]);
  const [expanded, setExpanded] = useState<string[]>([]);
  const [onlyConflict, setOnlyConflict] = useState(false);
  const [sort, setSort] = useState<{ k: Key; dir: 1 | -1 }>({ k: 'label', dir: 1 });
  const t = q.trim().toLowerCase();
  const rows = useMemo(() => {
    const r = ALL.filter((e) => (!types.length || types.includes(e.item.list)) && (!stats.length || stats.includes(statusOf(e)))
      && (!onlyConflict || e.item.conflicts.length > 0) && (!t || e.item.label.toLowerCase().includes(t) || e.item.text.toLowerCase().includes(t) || e.item.reason.toLowerCase().includes(t) || (subOf.get(e.item.label) ?? '').toLowerCase().includes(t)));
    const val = (e: Entry) => (sort.k === 'label' ? e.item.label : sort.k === 'type' ? e.item.list : sort.k === 'place' ? e.main || 'zzz' : sort.k === 'sub' ? subOf.get(e.item.label) ?? 'zzz' : statusOf(e));
    return r.sort((a, b) => (sort.k === 'label' ? natural(a.item.label, b.item.label) : String(val(a)).localeCompare(String(val(b))) || natural(a.item.label, b.item.label)) * sort.dir);
  }, [t, types, stats, onlyConflict, sort, ALL, subOf]);
  const toggle = <T,>(set: (f: (x: T[]) => T[]) => void, v: T) => set((x) => (x.includes(v) ? x.filter((y) => y !== v) : [...x, v]));
  const head = (k: Key, label: string) => (
    <th scope="col" aria-sort={sort.k === k ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}>
      <button type="button" className={s.th} onClick={() => setSort({ k, dir: sort.k === k && sort.dir === 1 ? -1 : 1 })} aria-label={`Sort by ${label}`}>{label}<span aria-hidden>{sort.k === k ? (sort.dir === 1 ? ' ↑' : ' ↓') : ''}</span></button>
    </th>
  );
  const jump = (e: Entry) => {
    if (e.place === 'left') { setLeftTab('left'); setView({ t: 'left' }); } else if (e.place === 'none') { setLeftTab('none'); setView({ t: 'left' }); } else if (e.place === 'c-not') { setLeftTab('not'); setView({ t: 'left' }); }
    else if (e.place === 'sending') setView({ t: 'sending' }); else return;
  };
  return (
    <section className={s.allItems} aria-label="All items">
      <div className={s.allTools}>
        <div className={s.filterRow} role="group" aria-label="Filter by type">
          <span>Type</span>
          {(['requirement', 'gate', 'criterion'] as const).map((k) => <button key={k} type="button" className={s.fchip} aria-pressed={types.includes(k)} onClick={() => toggle(setTypes, k)}>{k === 'gate' ? 'Pass/fail' : k === 'criterion' ? 'Criteria' : 'Requirements'}</button>)}
          <button type="button" className={s.fchip} aria-pressed={onlyConflict} onClick={() => setOnlyConflict(!onlyConflict)}>With a conflict</button>
        </div>
        <div className={s.filterRow} role="group" aria-label="Filter by status">
          <span>Status</span>
          {STATUSES.map((k) => <button key={k} type="button" className={s.fchip} aria-pressed={stats.includes(k)} onClick={() => toggle(setStats, k)}>{STATUS_LABEL[k]}</button>)}
          {(types.length > 0 || stats.length > 0 || onlyConflict || q) && <button type="button" className={s.linkBtn} onClick={() => { setTypes([]); setStats([]); setOnlyConflict(false); setQ(''); }}>Clear filters</button>}
        </div>
        <div className={s.allCount} aria-live="polite">Showing {rows.length} of {ALL.length} items</div>
      </div>
      <div className={s.tableWrap}>
        <table className={s.table}>
          <thead><tr>{head('label', 'Item')}{head('type', 'Type')}<th scope="col">Text</th>{head('place', 'Main place')}{head('sub', 'Sub-section')}<th scope="col">Also in</th>{head('status', 'Status and reason')}<th scope="col">Conflicts</th></tr></thead>
          <tbody>
            {rows.map((e) => {
              const i = e.item;
              const st = statusOf(e);
              const ex = expanded.includes(i.label);
              return (
                <tr key={i.label} data-on={open === i.label}>
                  <td><LabelChip label={i.label} hover={false} /></td>
                  <td><TypeBadge item={i} /></td>
                  <td className={s.cellText}>
                    <button type="button" className={s.cellBtn} aria-expanded={ex} aria-label={`${ex ? 'Hide' : 'Show'} the full text of ${i.label}`} onClick={() => setExpanded((x) => (ex ? x.filter((y) => y !== i.label) : [...x, i.label]))}><span className={ex ? undefined : s.clamp} style={ex ? undefined : { WebkitLineClamp: 2 }}>{i.text}</span></button>
                    {i.same_as && <span className={s.note}>same as {i.same_as}</span>}
                    {ex && i.say && <p className={s.cellSay}>{i.nothing_to_write ? <b>Nothing to write. </b> : <b>What to say </b>}{i.say}</p>}
                  </td>
                  <td><Where e={e} /></td>
                  <td className={s.subCell}>{subOf.get(i.label)}</td>
                  <td className={s.alsoCell}>{e.place === 'c-parts' ? e.item.places.map((k) => <PlaceLink key={k} k={k} label={i.label} />) : e.also.map((k) => <PlaceLink key={k} k={k} label={i.label} />)}</td>
                  <td><span className={`${s.status} ${s['st' + st.replace(/\s/g, '')]}`}>{STATUS_LABEL[st]}</span>{i.reason && <span className={`${s.cellReason} ${ex ? '' : s.clamp}`} style={ex ? undefined : { WebkitLineClamp: 2 }}>{i.reason}</span>}{['left', 'none', 'sending', 'c-not'].includes(e.place) && <button type="button" className={s.linkBtn} onClick={() => jump(e)} aria-label={`Open ${i.label} in its list`}>Open list</button>}</td>
                  <td><ConflictMark label={i.label} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {rows.length === 0 && <p className={s.empty}>No item matches these filters.</p>}
      </div>
    </section>
  );
}
