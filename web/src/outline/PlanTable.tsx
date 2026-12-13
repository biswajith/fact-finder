// The Plan table: a shaded row per section in the buyer's order (tick box, number, title, what scores it, requirements, page limit, and the five
// planning fields edited in the row), a row under it for each requirement and one for the mentions; then the groups outside the sections.
// A row's requirements show when its key is in `open`; the table starts with none open (the ▸/▾ button on a row opens it).
import { Fragment } from 'react';
import { cleanTitle, KIND_NAME } from '../lib/outlinePageView';
import { overLimit, type GroupRow, type PlanRow, type ReqRow, type SectionRow } from '../lib/outlinePlan';
import { isChecklist } from '../lib/outlineSection';
import type { LivePart } from '../lib/outlineLive';
import { LabelLink } from './Chips';
import { useO } from './ctx';
import { DueField, OwnerField, PagesField, ReviewerField, StatusField } from './PlanFields';
import type { Saver } from './usePlanSave';
import styles from './plan.module.css';

const COLS = 11;

/** One requirement under its section: its label (opens the drawer), pass/fail, the buyer's heading it came from, and the buyer's words in two lines. */
function ReqLine({ r }: { r: ReqRow }) {
  return (
    <tr className={styles.req} data-req={r.item.label}>
      <td /><td />
      <td colSpan={COLS - 2}>
        <div className={styles.reqLine}>
          <LabelLink label={r.item.label} />
          {r.pass && <span className={styles.tag} data-gate>pass/fail</span>}
          {r.criterion && <span className={styles.tag}>criterion</span>}
          {r.heading && <span className={styles.note}>buyer&apos;s {r.heading}</span>}
          <span className={styles.reqText}>{r.item.text}</span>
          {r.item.reason && <span className={styles.note}>{r.item.reason}</span>}
        </div>
      </td>
    </tr>
  );
}

/** "Also mention in one line: R45 (answered in 1)". */
function AlsoLine({ s }: { s: SectionRow }) {
  const { numbers, goPlace } = useO();
  if (!s.also.length) return null;
  return (
    <tr className={`${styles.req} ${styles.also}`}>
      <td /><td />
      <td colSpan={COLS - 2}>
        <span className={styles.note}>Also mention in one line:</span>{' '}
        {s.also.map((a, i) => (
          <span key={a.label}>{i > 0 && ', '}<LabelLink label={a.label} /> <span className={styles.note}>(answered in <button type="button" className={styles.title} onClick={() => goPlace(a.main, a.label)}>{numbers[a.main] ?? a.main}</button>)</span></span>
        ))}
      </td>
    </tr>
  );
}

interface RowProps { open: boolean; toggle: () => void }

/** A section's kind ("Form · checklist") and the mark of a section the outline added. */
function KindTags({ p }: { p: LivePart }) {
  return (
    <>
      <span className={styles.tag}>{KIND_NAME[p.kind] ?? p.kind}{isChecklist(p) ? ' · checklist' : ''}</span>
      {p.proposed && <span className={styles.tag} data-added>added</span>}
    </>
  );
}

/** A count in a run: "…" before the items are placed, "3+" while they are, the number once the check has begun. */
const countWord = (n: number, c: SectionRow['counting']): string => (c === 'unknown' ? '…' : c === 'growing' ? `${n}+` : String(n));

function ScoredBy({ s }: { s: SectionRow }) {
  if (s.counting === 'unknown') return <span className={styles.wait}>…</span>;
  return s.scoredBy.length ? <>{s.scoredBy.map((l) => <LabelLink key={l} label={l} />)}</> : <span className={styles.note}>—</span>;
}

function SectionLine({ s, open, toggle, picked, pick, saver }: RowProps & { s: SectionRow; picked: boolean; pick: () => void; saver: Saver }) {
  const { numbers, go, run } = useO();
  const p = s.part;
  const over = overLimit([p], numbers).length > 0;
  return (
    <tr className={styles.sec} data-picked={picked || undefined} data-section={p.key} data-flash={p.flash || undefined}>
      <td>{!run && <input type="checkbox" checked={picked} onChange={pick} aria-label={`Select section ${s.no}`} />}</td>
      <td className={styles.num}><button type="button" className={styles.fold} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the requirements of section ${s.no}`} onClick={toggle}>{open ? '▾' : '▸'}</button>{s.no}</td>
      <td>
        <button type="button" className={styles.title} onClick={() => go({ t: 'part', key: p.key })}>{cleanTitle(p.title)}</button>
        <KindTags p={p} />
      </td>
      <td><ScoredBy s={s} /></td>
      <td>{countWord(s.total, s.counting)}{s.gates > 0 && <span className={styles.tag} data-gate title="pass/fail">{s.gates}</span>}</td>
      <td className={styles.limit} data-over={over || undefined}>{p.limit || <span className={styles.note}>none</span>}</td>
      <td><PagesField part={p} no={s.no} save={saver.save} /></td>
      <td><OwnerField keys={[p.key]} value={p.owner} label={`Owner of section ${s.no}`} save={saver.save} /></td>
      <td><ReviewerField part={p} no={s.no} save={saver.save} /></td>
      <td><DueField part={p} no={s.no} save={saver.save} /></td>
      <td><StatusField part={p} no={s.no} save={saver.save} /></td>
    </tr>
  );
}

function GroupLine({ g, open, toggle, saver }: RowProps & { g: GroupRow; saver: Saver }) {
  const { go } = useO();
  const view = g.key === 'left' ? ({ t: 'left', tab: 'left' } as const) : ({ t: g.key } as const);
  return (
    <tr className={`${styles.sec} ${styles.group}`} data-group={g.key}>
      <td />
      <td className={styles.num}><button type="button" className={styles.fold} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the requirements of ${g.title}`} onClick={toggle}>{open ? '▾' : '▸'}</button></td>
      <td><button type="button" className={styles.title} onClick={() => go(view)}>{g.title}</button> <span className={styles.note}>{g.note}</span></td>
      <td />
      <td>{g.reqs.length}</td>
      <td /><td />
      <td>{g.owner !== null && <OwnerField keys={[g.key]} value={g.owner} label={`Owner of ${g.title}`} save={saver.save} />}</td>
      <td /><td /><td />
    </tr>
  );
}

export interface PlanTableProps {
  rows: PlanRow[]; open: ReadonlySet<string>; toggle: (key: string) => void;
  sel: Set<string>; pick: (key: string) => void; pickAll: (on: boolean) => void; saver: Saver;
}

export function PlanTable({ rows, open: openKeys, toggle, sel, pick, pickAll, saver }: PlanTableProps) {
  const { run } = useO();
  const sections = rows.filter((r): r is SectionRow => r.t === 'section');
  const allOn = sections.length > 0 && sections.every((s) => sel.has(s.key));
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table} aria-label="Proposal outline plan">
        <colgroup>{Array.from({ length: COLS }, (_, i) => <col key={i} />)}</colgroup>
        <thead>
          <tr>
            <th>{!run && <input type="checkbox" checked={allOn} onChange={(e) => pickAll(e.currentTarget.checked)} aria-label="Select every section shown" />}</th>
            <th>#</th><th>Section · requirement</th><th>Scored by</th><th>Req.</th><th>Page limit</th><th>Pages</th><th>Owner</th><th>Reviewer</th><th>Draft due</th><th>Status</th>
          </tr>
        </thead>
        {rows.map((r) => {
          const open = openKeys.has(r.key);
          return (
            <tbody key={r.key}>
              {r.t === 'section'
                ? <SectionLine s={r} open={open} toggle={() => toggle(r.key)} picked={sel.has(r.key)} pick={() => pick(r.key)} saver={saver} />
                : <GroupLine g={r} open={open} toggle={() => toggle(r.key)} saver={saver} />}
              {open && <Fragment>{r.reqs.map((x) => <ReqLine key={x.item.label} r={x} />)}{r.t === 'section' && <AlsoLine s={r} />}</Fragment>}
            </tbody>
          );
        })}
      </table>
      {rows.length === 0 && <p className={styles.empty}>{run ? "Sections appear here as the agent finds them in the buyer's format." : 'No section or requirement matches.'}</p>}
    </div>
  );
}
