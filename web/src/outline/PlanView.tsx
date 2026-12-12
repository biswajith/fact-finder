// The Plan view: the whole proposal outline in one table, for the proposal manager to review and hand out. A summary line, the tools (filter by
// owner, pass/fail only, find a requirement, quick selects, fold, CSV), the table, and one line on pages. Sections ticked are changed together.
import { useState } from 'react';
import { InlineError } from '../ui/InlineError';
import {
  NO_OWNER, NO_PLAN_FILTER, STATUS_LIST, changedLine, csvText, overLimit, overWords, ownerNames, planRows, planStats, previousOf, quickSelect, undoBodies, visibleRows,
  type Field, type PlanFilter, type Quick,
} from '../lib/outlinePlan';
import { useO } from './ctx';
import { AppliedLine, BulkBar, type Applied } from './PlanBulk';
import { PlanTable } from './PlanTable';
import { usePlanSave } from './usePlanSave';
import outline from './outline.module.css';
import styles from './plan.module.css';

const QUICKS: { key: Quick; name: string }[] = [{ key: 'all', name: 'all' }, { key: 'noowner', name: 'no owner' }, { key: 'noreviewer', name: 'no reviewer' }, { key: 'notstarted', name: 'not started' }];

function Summary() {
  const { o, numbers } = useO();
  const s = planStats(o.parts);
  const over = overLimit(o.parts, numbers).length > 0;
  const of = (n: number) => `${n}/${s.sections}`;
  return (
    <p className={styles.ready} aria-label="Plan summary">
      <span className={styles.stat} data-warn={s.owned < s.sections || undefined}><b>{of(s.owned)}</b> owned</span>
      <span className={styles.stat} data-warn={s.reviewed < s.sections || undefined}><b>{of(s.reviewed)}</b> have a reviewer{s.selfReview > 0 && <span data-warn> · {s.selfReview} review their own</span>}</span>
      <span className={styles.stat} data-warn={s.dated < s.sections || undefined}><b>{of(s.dated)}</b> have a draft due date</span>
      <span className={styles.stat} data-bad={over || undefined}><b>{s.pages}</b> pages{over && ' · over the limit'}</span>
      <span className={styles.stat}><b>{s.requirements}</b> requirements, <b>{s.gates}</b> pass/fail</span>
      <span className={styles.stat}>{STATUS_LIST.map((x) => `${x} ${s.status[x]}`).join(' · ')}{o.due ? ` · bid due ${o.due.value}` : ''}</span>
    </p>
  );
}

function Tools({ f, set, quick, download, count }: { f: PlanFilter; set: (f: PlanFilter) => void; quick: (k: Quick) => void; download: () => void; count: number }) {
  const { o } = useO();
  return (
    <div className={styles.toolbar} role="toolbar" aria-label="Plan tools">
      <label>Owner
        <select value={f.owner} onChange={(e) => set({ ...f, owner: e.currentTarget.value })}>
          <option value="">Everyone</option><option value={NO_OWNER}>No owner</option>
          {ownerNames(o.parts).map((n) => <option key={n}>{n}</option>)}
        </select>
      </label>
      <label><input type="checkbox" checked={f.gate} onChange={(e) => set({ ...f, gate: e.currentTarget.checked })} /> Pass/fail only</label>
      <input type="search" placeholder="Find a requirement…" aria-label="Find a requirement" value={f.q} onChange={(e) => set({ ...f, q: e.currentTarget.value })} />
      <span className={styles.quick} role="group" aria-label="Select sections">Select:
        {QUICKS.map((q) => <button key={q.key} type="button" className={outline.linkBtn} onClick={() => quick(q.key)}>{q.name}</button>)}
      </span>
      <span className={outline.grow} />
      <button type="button" className={outline.btn} onClick={() => set({ ...f, sectionsOnly: !f.sectionsOnly })}>{f.sectionsOnly ? 'Show every requirement' : 'Sections only'}</button>
      <button type="button" className={outline.btn} disabled={count === 0} onClick={download}>Download CSV</button>
    </div>
  );
}

/** The line under the table: the pages in all, and a section over its own page limit in red. No limit is shared or made up. */
function PagesLine() {
  const { o, numbers } = useO();
  const total = planStats(o.parts).pages;
  const over = overLimit(o.parts, numbers);
  const limited = o.parts.some((p) => /\d+\s*pages?\b/i.test(p.limit));
  const text = over.length ? `Over the buyer's limit: ${over.map(overWords).join('; ')}.` : limited ? "Every section with a page limit is within it." : 'No section has a page limit from the buyer, so nothing is checked.';
  return <p className={styles.pages} data-over={over.length > 0 || undefined} aria-label="Pages">{text} All sections: {total} pages.</p>;
}

function download(csv: string): void {
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' })), download: 'proposal-outline-plan.csv' });
  a.click();
  URL.revokeObjectURL(a.href);
}

export function PlanView() {
  const { bid, o, numbers, run } = useO();
  const saver = usePlanSave(bid);
  const [filter, setFilter] = useState<PlanFilter>(NO_PLAN_FILTER);
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [done, setDone] = useState<Applied | null>(null);
  const rows = visibleRows(planRows(o, numbers), filter);
  const flip = (s: Set<string>, k: string) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; };
  const keys = o.parts.filter((p) => sel.has(p.key)).map((p) => p.key);
  const apply = async (field: Field, value: string) => {
    const previous = previousOf(o.parts, keys, field);
    if (!(await saver.save(keys, field, value))) return;
    setSel(new Set());
    setDone({ field, value, text: changedLine(field, value, keys, numbers), undo: () => { void saver.saveAll(undoBodies(field, previous)).then((ok) => { if (ok) setDone(null); }); } });
  };
  return (
    <div className={styles.plan} aria-label="Plan">
      <h2>Plan</h2>
      <p className={styles.lede}>The whole proposal outline in one table, in the buyer&apos;s order: every section, what scores it, every requirement it must answer, and who writes it, who reviews it, in how many pages, by when. Edit in the row, or tick several sections and set them together.</p>
      {run ? <p className={styles.note}>The outline is being made. The plan is here when it is done.</p> : (
        <>
          <Summary />
          <Tools f={filter} set={setFilter} quick={(k) => setSel(new Set(quickSelect(o.parts, k)))} count={rows.length} download={() => download(csvText(rows))} />
          {saver.error !== null && saver.error !== undefined && <InlineError title="The change was not made" error={saver.error} />}
          <BulkBar n={keys.length} parts={o.parts} apply={(f, v) => void apply(f, v)} clear={() => setSel(new Set())} />
          {done && <AppliedLine done={done} />}
          <PlanTable rows={rows} sectionsOnly={filter.sectionsOnly} closed={closed} toggle={(k) => setClosed((c) => flip(c, k))} sel={sel} pick={(k) => setSel((s) => flip(s, k))}
            pickAll={(on) => setSel(new Set(on ? rows.filter((r) => r.t === 'section').map((r) => r.key) : []))} saver={saver} />
          <PagesLine />
        </>
      )}
    </div>
  );
}
