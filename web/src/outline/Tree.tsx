// The outline's nav: the views, the sections numbered, the find box, and the lists outside the sections.
import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { planStats } from '../lib/outlinePlan';
import {
  cleanTitle, findIn, madeLine, navSections, needsOf, partRowName, short, viewOfEntry, whereLine, type Entry, type View,
} from '../lib/outlinePageView';
import { beatLine, lastBeat } from '../lib/outlineBuild';
import type { LivePart } from '../lib/outlineLive';
import { Spin } from './Beats';
import { useO } from './ctx';
import { repairCounts } from './Fixed';
import drafting from './drafting.module.css';
import styles from './outline.module.css';

function Row({ on, onClick, label, n, children }: { on: boolean; onClick: () => void; label: string; n?: ReactNode; children: ReactNode }) {
  return (
    <button type="button" data-nav className={styles.navRow} aria-current={on ? 'true' : undefined} aria-label={label} onClick={onClick}>
      {children}{n !== undefined && <span className={styles.navN}>{n}</span>}
    </button>
  );
}

const STATE_TAG: Record<LivePart['state'], string> = { ready: '', waiting: 'waiting', placing: 'placing', writing: 'writing' };

/** What follows a section's title in the nav: being fixed, an open conflict, where it is in a run, how many items. */
function Badges({ p, warn, tag }: { p: LivePart; warn: number; tag: string }) {
  return (
    <>
      {p.fixing !== undefined && <i className={styles.fixDot} title={`Being fixed: ${p.fixing}`} />}
      {warn > 0 && <i className={styles.warnDot} title={`${warn} open conflict${warn > 1 ? 's' : ''}`} />}
      {(p.state === 'placing' || p.state === 'writing') && <Spin />}
      {tag && <em className={styles.partTag}>{tag}</em>}
      {p.items.length}
    </>
  );
}

/** The button of a section: its number, title, ✦ when added, how many items it answers, a dot for an open conflict; it opens the section. */
function PartButton({ p }: { p: LivePart }) {
  const { view, numbers, o, go } = useO();
  const warn = o.conflicts.filter((c) => c.parts.includes(p.key)).length;
  const tag = STATE_TAG[p.state];
  const name = partRowName(p, numbers[p.key] ?? 0, warn, [tag, p.fixing !== undefined ? 'being fixed' : ''].filter(Boolean).join(', '));
  return (
    <Row on={view.t === 'part' && view.key === p.key} onClick={() => go({ t: 'part', key: p.key })} label={name} n={<Badges p={p} warn={warn} tag={tag} />}>
      <span className={styles.navNo}>{numbers[p.key] || ''}</span>
      <span className={styles.navTitle}>{p.proposed && <span className={styles.proposedMark} title="Added: the buyer's format does not name it" aria-hidden>✦</span>}{cleanTitle(p.title)}</span>
    </Row>
  );
}

function PartRow({ p }: { p: LivePart }) {
  return <li data-key={p.key} data-state={p.state} data-fixing={p.fixing !== undefined || undefined} data-flash={p.flash || undefined}><PartButton p={p} /></li>;
}

function Parts() {
  const { o } = useO();
  return (
    <>
      {navSections(o).map((s) => (
        <section key={s.heading} aria-label={s.heading}>
          <div className={styles.navHeading}>{s.heading}</div>
          <ul>{s.parts.map((p) => <PartRow key={p.key} p={p} />)}</ul>
        </section>
      ))}
    </>
  );
}

function Results() {
  const { o, index, q, go, openItem } = useO();
  const found = findIn(o, index, q);
  const open = (e: Entry) => { go(viewOfEntry(e, o)); openItem(e.item.label); };
  return (
    <div className={styles.results} aria-label="Search results" role="region">
      <div className={styles.navHeading}>{found.parts.length} section{found.parts.length === 1 ? '' : 's'} · {found.items.length} item{found.items.length === 1 ? '' : 's'}</div>
      <ul>{found.parts.map((p) => <PartRow key={p.key} p={p} />)}</ul>
      <ul>
        {found.items.slice(0, 40).map((e) => (
          <li key={e.item.label}>
            <button type="button" data-nav className={styles.resRow} onClick={() => open(e)} aria-label={`Open item ${e.item.label}`}>
              <b>{e.item.label}</b><span>{short(e.item.text, 80)}</span><small>{whereLine(e, o)}</small>
            </button>
          </li>
        ))}
      </ul>
      {found.items.length > 40 && <p className={styles.muted}>and {found.items.length - 40} more: use a longer word.</p>}
      {!found.parts.length && !found.items.length && <p className={styles.muted}>Nothing found for &quot;{q}&quot;.</p>}
    </div>
  );
}

/** Pinned while a run goes: where it is, or the fix it is making. */
function DraftingEntry() {
  const { run, view, go } = useO();
  if (!run) return null;
  const f = run.current;
  const now = f ? `${beatLine(lastBeat(f))}` : run.step || 'Starting';
  return (
    <ul className={styles.inbox}>
      <li data-state="running" className={drafting.entry}>
        <Row on={view.t === 'drafting'} onClick={() => go({ t: 'drafting' })} label={`Drafting now: ${now}`}>
          <Spin /><span className={styles.navTitle}><b>Drafting now</b><em data-live>{now}</em></span>
        </Row>
      </li>
    </ul>
  );
}

/** After a run, and on any outline whose check fixed something: the record of what was fixed, which can be put away. */
function FixedEntry() {
  const { o, run, view, go } = useO();
  const [gone, setGone] = useState(false);
  const c = repairCounts(o.repair.findings);
  if (run || gone || (c.fixed === 0 && c.forYou === 0)) return null;
  const words = [c.fixed ? `${c.fixed} fixed` : '', c.forYou ? `${c.forYou} for you` : ''].filter(Boolean).join(', ');
  return (
    <ul className={styles.inbox}>
      <li data-state="done" className={drafting.entry}>
        <Row on={view.t === 'fixed'} onClick={() => go({ t: 'fixed' })} label={`What I fixed, ${words}`}>
          <span className={drafting.tick} aria-hidden="true" /><span className={styles.navTitle}><b>What I fixed</b><em>{words}</em></span>
        </Row>
        <button type="button" className={drafting.dismiss} aria-label="Dismiss what I fixed" onClick={() => setGone(true)}>✕</button>
      </li>
    </ul>
  );
}

function Inbox() {
  const { o, run, view, go } = useO();
  const needs = needsOf(o).total + (run?.asking.length ?? 0);
  const live = o.instructions.filter((i) => i.state !== 'withdrawn').length;
  const owned = planStats(o.parts).owned;
  const on = (t: View['t']) => view.t === t;
  return (
    <ul className={styles.inbox}>
      <li><Row on={on('needs')} onClick={() => go({ t: 'needs' })} label={`Needs you, ${needs}`} n={needs || undefined}><span className={styles.navTitle}><b>Needs you</b></span></Row></li>
      <li><Row on={on('plan')} onClick={() => go({ t: 'plan' })} label={`Plan, ${owned} of ${o.parts.length} owned`} n={`${owned}/${o.parts.length} owned`}><span className={styles.navTitle}><b>Plan</b></span></Row></li>
      <li><Row on={on('summary')} onClick={() => go({ t: 'summary' })} label="Summary"><span className={styles.navTitle}><b>Summary</b><em>where every item went</em></span></Row></li>
      <li><Row on={on('instr')} onClick={() => go({ t: 'instr' })} label={`Your instructions, ${live}`} n={live}><span className={styles.navTitle}><b>Your instructions</b></span></Row></li>
    </ul>
  );
}

function Foot() {
  const { o, view, go } = useO();
  const on = (t: View['t']) => view.t === t;
  const lefts = o.left_out.length + o.no_response.length + o.not_criteria.length + o.not_placed.length;
  return (
    <div className={styles.navFoot}>
      <Row on={on('whole')} onClick={() => go({ t: 'whole' })} label="Whole response" n={o.whole.length + o.whole_criteria.length}><span className={styles.navTitle}>Whole response</span></Row>
      <Row on={on('sending')} onClick={() => go({ t: 'sending' })} label="Packaging and sending" n={o.sending.length}><span className={styles.navTitle}>Packaging and sending</span></Row>
      <Row on={on('left')} onClick={() => go({ t: 'left', tab: 'left' })} label="Left out and not criteria" n={lefts}><span className={styles.navTitle}>Left out &amp; not criteria</span></Row>
    </div>
  );
}

export function Tree() {
  const { o, run, view, go, q, setQ, brief } = useO();
  const nav = useRef<HTMLElement>(null);
  const all = view.t === 'all';
  const keys = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    const rows = Array.from(nav.current?.querySelectorAll<HTMLElement>('[data-nav], input[type=search]') ?? []);
    const next = rows[Math.max(0, Math.min(rows.length - 1, rows.indexOf(document.activeElement as HTMLElement) + (e.key === 'ArrowDown' ? 1 : -1)))];
    if (next) { e.preventDefault(); next.focus(); }
  };
  return (
    <nav className={styles.nav} aria-label="Outline" ref={nav} onKeyDown={keys}>
      <div className={styles.navHead}>
        <h1>Proposal outline</h1>
        <p>{run && o.parts.length > 0 ? 'Being drafted now' : run && !o.id ? 'Being made now' : madeLine(o.created, o.about)} · {o.counts.items} items</p>
        <div className={styles.toggle} role="group" aria-label="View">
          <button type="button" aria-pressed={!all} onClick={() => go(brief)}>Outline</button>
          <button type="button" aria-pressed={all} onClick={() => go({ t: 'all' })}>All items</button>
        </div>
        <div className={styles.find}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14" /></svg>
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={all ? 'Filter the table' : 'Find a section or item, e.g. R98'} aria-label="Find a section or an item" />
        </div>
      </div>
      <div className={styles.navScroll}>
        <DraftingEntry />
        {q.trim() && !all ? <Results /> : <><FixedEntry /><Inbox /><Parts /></>}
      </div>
      <Foot />
    </nav>
  );
}

