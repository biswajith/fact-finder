import { useMemo, useState, type ReactNode } from 'react';
import { useAssistant } from '../assistant/AssistantContext';
import { Pop, Spark } from '../assistant/ai';
import { allBids, BUCKETS, bucketOf, daysSince, dueText, dayLabel, isOpen, shortName, STATUSES, type Bucket, type BidStatus, type MockBid } from '../assistant/bids';
import { Composer } from '../assistant/Composer';
import { setPinned, usePinned } from '../assistant/pins';
import { href, useRoute, withQuery } from '../router';
import { useIntake } from '../store';
import styles from './BidsPage.module.css';

type Scope = 'mine' | 'shared' | 'all';
type Sort = 'due' | 'changed' | 'name';
const DUE_OPTIONS: Bucket[] = ['Overdue', 'This week', 'This month', 'Later', 'No date'];
const OWNERS = ['You', ...Array.from(new Set(allBids.map((b) => b.owner).filter((o) => o !== 'You'))).sort()];
const SORTS: { key: Sort; label: string }[] = [{ key: 'due', label: 'Due date' }, { key: 'changed', label: 'Last changed' }, { key: 'name', label: 'Name' }];

interface Filters { scope: Scope; q: string; status: string[]; due: string[]; owner: string[]; conf: boolean; sort: Sort }
const list = (v: string | null) => (v ? v.split(',') : []);

/** The saved views: static presets that set the filters. */
const VIEWS: { label: string; set: Partial<Filters> }[] = [
  { label: 'Due this month', set: { due: ['Overdue', 'This week', 'This month'] } },
  { label: 'Open conflicts', set: { conf: true } },
  { label: 'Submitted', set: { status: ['Submitted'] } },
];
const same = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));
const isView = (f: Filters, v: Partial<Filters>) =>
  f.scope === 'all' && !f.q && same(f.status, v.status ?? []) && same(f.due, v.due ?? []) && same(f.owner, []) && f.conf === !!v.conf;

const inScope = (b: MockBid, s: Scope) => s === 'all' || (s === 'mine' ? b.owner === 'You' : b.shared);
function matches(b: MockBid, f: Filters, withScope = true): boolean {
  if (withScope && !inScope(b, f.scope)) return false;
  const q = f.q.trim().toLowerCase();
  if (q && !`${b.name} ${b.customer}`.toLowerCase().includes(q)) return false;
  if (f.status.length && !f.status.includes(b.status)) return false;
  if (f.due.length && !f.due.includes(bucketOf(b))) return false;
  if (f.owner.length && !f.owner.includes(b.owner)) return false;
  if (f.conf && !b.conflicts) return false;
  return true;
}
function sorted(rows: MockBid[], sort: Sort): MockBid[] {
  const r = [...rows];
  if (sort === 'name') return r.sort((a, b) => a.name.localeCompare(b.name));
  if (sort === 'changed') return r.sort((a, b) => b.modified.localeCompare(a.modified));
  return r.sort((a, b) => {
    const x = BUCKETS.indexOf(bucketOf(a)) - BUCKETS.indexOf(bucketOf(b));
    if (x) return x;
    if (bucketOf(a) === 'Closed') return (b.due ?? '').localeCompare(a.due ?? '');
    return (a.due ?? '').localeCompare(b.due ?? '');
  });
}

const Star = ({ on }: { on: boolean }) => <svg width="15" height="15" viewBox="0 0 16 16" fill={on ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden><path d="M8 1.6l2 4.2 4.5.6-3.3 3.1.8 4.5L8 11.7 4 14l.8-4.5L1.5 6.4 6 5.8z" /></svg>;
const Search = () => <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14" /></svg>;
const Caret = () => <svg width="9" height="9" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M3 6l5 5 5-5" /></svg>;

const TINTS = ['#e8f0fe', '#fde8ef', '#e6f6ee', '#fff1dc', '#efe9ff'];
function Avatar({ name }: { name: string }) {
  const initials = name === 'You' ? 'Y' : name.split(' ').map((p) => p[0]).join('');
  const tint = name === 'You' ? '#efe9ff' : TINTS[name.length % TINTS.length];
  return <span className={styles.avatar} style={{ background: tint }} title={name === 'You' ? 'Owned by you' : `Owned by ${name}`} aria-hidden>{initials}</span>;
}
const ownerLabel = (o: string) => (o === 'You' ? 'You' : `${o.split(' ')[0]} ${o.split(' ')[1][0]}.`);

function Filter({ label, options, value, onChange }: { label: string; options: string[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <Pop label={`${label} filter`} trigger={({ toggle }) => (
      <button type="button" className={styles.filter} data-on={value.length > 0} aria-label={`${label} filter${value.length ? `, ${value.length} selected` : ''}`} onClick={toggle}>
        {label}{value.length > 0 && <b>{value.length}</b>}<Caret />
      </button>
    )}>
      {() => (
        <div className={styles.opts} role="group" aria-label={label}>
          {options.map((o) => (
            <label key={o}><input type="checkbox" checked={value.includes(o)} onChange={() => onChange(value.includes(o) ? value.filter((x) => x !== o) : [...value, o])} />{o}</label>
          ))}
        </div>
      )}
    </Pop>
  );
}

function StatusChip({ s }: { s: BidStatus }) {
  return <span className={styles.status} data-s={s}>{s === 'Reading' && <i aria-hidden />}{s}</span>;
}

function Row({ b, picked, onPick, pinned }: { b: MockBid; picked: boolean; onPick: () => void; pinned: boolean }) {
  const { askAbout, openBid } = useAssistant();
  const due = dueText(b);
  const read = b.facts > 0;
  return (
    <div className={styles.row} role="row" data-picked={picked} aria-label={b.name}>
      <label className={styles.check}><input type="checkbox" checked={picked} onChange={onPick} aria-label={`Select ${b.name}`} /></label>
      <button type="button" className={styles.star} data-on={pinned} aria-pressed={pinned} aria-label={pinned ? `Unpin ${b.name}` : `Pin ${b.name}`} onClick={() => setPinned([b.bid_id], !pinned)}><Star on={pinned} /></button>
      <div className={styles.main}>
        <div className={styles.nameLine}>
          <button type="button" className={styles.name} onClick={() => openBid(b.bid_id)}>{b.name}</button>
          <span className={styles.cust}>{b.customer || 'No customer set'}</span>
        </div>
        <div className={styles.ai}><Spark size={11} />{b.ai}</div>
      </div>
      <div className={styles.due} data-tone={due.tone}>{due.text}{isOpen(b) && b.due && <small>{dayLabel(b.due)}</small>}</div>
      <div><StatusChip s={b.status} /></div>
      <div className={styles.owner}><Avatar name={b.owner} />{ownerLabel(b.owner)}</div>
      <div className={styles.num}>{read ? b.facts : <span className={styles.dash}>-</span>}</div>
      <div className={styles.num}>{read ? (b.conflicts ? <span className={styles.conf}>{b.conflicts}</span> : <span className={styles.dash}>0</span>) : <span className={styles.dash}>-</span>}</div>
      <div className={styles.actions}>
        <button type="button" disabled={!read} title={read ? undefined : 'Still being read'} aria-label={read ? `Ask about ${b.name}` : `Ask about ${b.name} (still being read)`} onClick={() => askAbout(b.bid_id)}>Ask</button>
        <button type="button" className={styles.go} aria-label={`Open ${b.name}`} onClick={() => openBid(b.bid_id)}>Open</button>
      </div>
    </div>
  );
}

function SelectionBar({ ids, notice, onAsk, onPin, onClear }: { ids: string[]; notice: ReactNode; onAsk: () => void; onPin: () => void; onClear: () => void }) {
  const pinned = usePinned();
  const allPinned = ids.every((id) => pinned.has(id));
  return (
    <div className={styles.barWrap}>
      <div className={styles.bar} role="region" aria-label="Selected bids">
        <span className={styles.barCount}>{ids.length} selected</span>
        <button type="button" className={styles.barAsk} onClick={onAsk}><Spark size={12} white />Ask about these</button>
        <button type="button" onClick={onPin}>{allPinned ? 'Unpin' : 'Pin'}</button>
        <button type="button" onClick={onClear}>Clear</button>
      </div>
      {notice && <p className={styles.notice} role="status">{notice}</p>}
    </div>
  );
}

export function BidsPage() {
  const { query, go } = useRoute();
  const { focusBids, max, open } = useAssistant();
  const { reset } = useIntake();
  const pinned = usePinned();
  const [sel, setSel] = useState<ReadonlySet<string>>(new Set());
  const [notice, setNotice] = useState<ReactNode>(null);

  const f: Filters = {
    scope: (['mine', 'shared', 'all'] as const).find((s) => s === query.get('scope')) ?? 'all',
    q: query.get('q') ?? '', status: list(query.get('status')), due: list(query.get('due')), owner: list(query.get('owner')),
    conf: query.get('conf') === '1', sort: (['due', 'changed', 'name'] as const).find((s) => s === query.get('sort')) ?? 'due',
  };
  const set = (change: Record<string, string | undefined>) => { setNotice(null); go(href('/bids', withQuery(query, change)), { replace: true }); };
  const active = !!(f.q || f.status.length || f.due.length || f.owner.length || f.conf);
  const clear = () => set({ q: undefined, status: undefined, due: undefined, owner: undefined, conf: undefined });
  const applyView = (v: Partial<Filters>) => set({ scope: undefined, q: undefined, status: v.status?.join(','), due: v.due?.join(','), owner: undefined, conf: v.conf ? '1' : undefined });

  const counts = useMemo(() => ({
    mine: allBids.filter((b) => matches(b, { ...f, scope: 'mine' })).length,
    shared: allBids.filter((b) => matches(b, { ...f, scope: 'shared' })).length,
    all: allBids.filter((b) => matches(b, { ...f, scope: 'all' })).length,
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [f.q, f.status.join(), f.due.join(), f.owner.join(), f.conf]);
  const rows = useMemo(
    () => sorted(allBids.filter((b) => matches(b, f)), f.sort),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [f.scope, f.q, f.status.join(), f.due.join(), f.owner.join(), f.conf, f.sort],
  );
  const picked = rows.filter((b) => sel.has(b.bid_id)).map((b) => b.bid_id);
  const toggle = (id: string) => { setNotice(null); setSel((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; }); };
  const allOn = rows.length > 0 && picked.length === rows.length;
  const filtered = active || f.scope !== 'all';
  const scopeLabel = filtered ? `${rows.length} filtered bid${rows.length === 1 ? '' : 's'}` : `All ${allBids.length} bids`;

  const askAboutPicked = () => {
    const ready = picked.filter((id) => allBids.find((b) => b.bid_id === id)!.facts > 0);
    const reading = picked.filter((id) => !ready.includes(id));
    if (ready.length > max) {
      setNotice(`The chat takes up to ${max} narrative proposals at once, and ${ready.length} are selected. Unselect ${ready.length - max} to continue.`);
      return;
    }
    if (ready.length === 0) { setNotice(`${reading.map(shortName).join(', ')} ${reading.length === 1 ? 'is' : 'are'} still being read, so it cannot be added to the chat yet.`); return; }
    focusBids(ready);
    setNotice(reading.length ? `${reading.map(shortName).join(', ')} ${reading.length === 1 ? 'is' : 'are'} still being read, so ${reading.length === 1 ? 'it was' : 'they were'} left out of the chat.` : null);
  };

  let lastGroup = '';
  return (
    <div className={styles.scroll}>
      <div className={styles.wrap}>
        <div className={styles.titleRow}>
          <h1 className={styles.h1}>Bids <span className={styles.total}>{filtered ? `${rows.length} of ${allBids.length}` : allBids.length}</span></h1>
          <label className={styles.search}><Search /><input type="search" aria-label="Search bids" placeholder="Search by name or customer" value={f.q} onChange={(e) => set({ q: e.target.value })} /></label>
          <button type="button" className={styles.newBid} onClick={() => { reset(); go('/bids/transit-hub-cctv/intake'); }}>New bid</button>
        </div>

        {!open && <div className={styles.ask}><Composer variant="line" scope={scopeLabel} /></div>}

        <div className={styles.tabsRow}>
          <div role="tablist" aria-label="Scope" className={styles.scopes}>
            {([['mine', 'Mine'], ['shared', 'Shared with me'], ['all', 'All']] as const).map(([k, label]) => (
              <button key={k} type="button" role="tab" aria-selected={f.scope === k} onClick={() => set({ scope: k === 'all' ? undefined : k })}>{label}<span>{counts[k]}</span></button>
            ))}
          </div>
          <span className={styles.spacer} />
          <div className={styles.views} role="group" aria-label="Saved views">
            <span>Views</span>
            {VIEWS.map((v) => <button key={v.label} type="button" aria-pressed={isView(f, v.set)} onClick={() => applyView(v.set)}>{v.label}</button>)}
          </div>
        </div>

        <div className={styles.filters} role="group" aria-label="Filters">
          <Filter label="Status" options={STATUSES} value={f.status} onChange={(v) => set({ status: v.join(',') })} />
          <Filter label="Due" options={DUE_OPTIONS} value={f.due} onChange={(v) => set({ due: v.join(',') })} />
          <Filter label="Owner" options={OWNERS} value={f.owner} onChange={(v) => set({ owner: v.join(',') })} />
          <button type="button" className={styles.filter} data-on={f.conf} aria-pressed={f.conf} onClick={() => set({ conf: f.conf ? undefined : '1' })}>Open conflicts</button>
          {active && <button type="button" className={styles.clear} onClick={clear}>Clear filters</button>}
          <span className={styles.spacer} />
          <label className={styles.sort}>Sort<select aria-label="Sort by" value={f.sort} onChange={(e) => set({ sort: e.target.value === 'due' ? undefined : e.target.value })}>{SORTS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}</select></label>
        </div>

        <div className={styles.table} role="table" aria-label="Bids">
          <div className={`${styles.row} ${styles.head}`} role="row">
            <label className={styles.check}><input type="checkbox" checked={allOn} ref={(el) => { if (el) el.indeterminate = picked.length > 0 && !allOn; }} aria-label="Select all shown bids" onChange={() => { setNotice(null); setSel(allOn ? new Set() : new Set(rows.map((b) => b.bid_id))); }} /></label>
            <span />
            <span>Bid</span><span>Due</span><span>Status</span><span className={styles.ownerH}>Owner</span><span className={styles.num}>Facts</span><span className={styles.num}>Conflicts</span><span />
          </div>
          {rows.length === 0 && (
            <div className={styles.empty}>
              <p><b>No bids match{f.q ? <> “{f.q}”</> : ''}.</b></p>
              <p>Try a shorter search or fewer filters{f.scope !== 'all' ? ', or look in All' : ''}.</p>
              <button type="button" onClick={() => { clear(); if (f.scope !== 'all') set({ scope: undefined }); }}>Clear filters</button>
            </div>
          )}
          {rows.map((b) => {
            const g = f.sort === 'due' ? bucketOf(b) : '';
            const head = g && g !== lastGroup;
            lastGroup = g;
            return (
              <div key={b.bid_id}>
                {head && <div className={styles.group} role="rowgroup">{g}<span>{rows.filter((x) => bucketOf(x) === g).length}</span></div>}
                <Row b={b} picked={sel.has(b.bid_id)} onPick={() => toggle(b.bid_id)} pinned={pinned.has(b.bid_id)} />
              </div>
            );
          })}
        </div>
        <p className={styles.foot}>{rows.length} bid{rows.length === 1 ? '' : 's'} shown · {rows.filter((b) => daysSince(b.modified) <= 7).length} changed this week</p>

        {picked.length > 0 && (
          <SelectionBar ids={picked} notice={notice} onAsk={askAboutPicked} onPin={() => setPinned(picked, !picked.every((id) => pinned.has(id)))} onClear={() => { setSel(new Set()); setNotice(null); }} />
        )}
      </div>
    </div>
  );
}
