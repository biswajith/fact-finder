import { useState } from 'react';
import { daysTo, dayLabel } from '../assistant/bids';
import { useO, type LeftTab } from './ctx';
import { COUNTS, CRIT_TOTAL, ITEM_TOTAL, cleanTitle, page, sectionNo, type Place } from './data';
import { splitFor } from './subs';
import { liveCounts } from './replay';
import s from './outline.module.css';

const SEGMENTS: { place: Place; label: string; tone: string }[] = [
  { place: 'parts', label: 'In parts', tone: 'segA' }, { place: 'whole', label: 'Whole response', tone: 'segB' }, { place: 'sending', label: 'Sending', tone: 'segC' },
  { place: 'left', label: 'Left out', tone: 'segD' }, { place: 'none', label: 'No response', tone: 'segE' }, { place: 'notplaced', label: 'Not placed', tone: 'segF' },
];
const CRIT: { place: Place; label: string; tone: string }[] = [
  { place: 'c-parts', label: 'Scored in parts', tone: 'segA' }, { place: 'c-whole', label: 'Scored across the whole', tone: 'segB' }, { place: 'c-not', label: 'Not a criterion', tone: 'segE' },
];
const SOURCE: Record<string, string> = { document: 'from the RFP', team: 'set by the team', internal: 'from our own records' };
const camel = (p: Place) => (p === 'c-parts' ? 'cParts' : p === 'c-whole' ? 'cWhole' : p === 'c-not' ? 'cNot' : p);

function Due() {
  const iso = page.due.value.slice(0, 10);
  const d = daysTo(iso);
  const when = d === 0 ? 'today' : d > 0 ? `in ${d} day${d === 1 ? '' : 's'}` : `passed ${-d} days ago`;
  return (
    <p className={s.due} data-late={d < 0}>
      <b>Due {dayLabel(iso)}{page.due.value.length > 10 ? `, ${page.due.value.slice(11)}` : ''}</b> · {when} · {page.due.doc ? `in the ${page.due.doc}` : SOURCE[page.due.source]}
    </p>
  );
}

/** One bar. Each segment is a link: it opens the entry that holds those items; "in parts" lists the parts. */
function Bar({ title, total, segs }: { title: string; total: number; segs: { place: Place; label: string; tone: string }[] }) {
  const { setView, setLeftTab, goPlace, live, liveOn } = useO();
  const [open, setOpen] = useState<Place | null>(null);
  // While the outline is drafted the bars show what has been placed; "Not placed yet" is the rest, and shrinks to 0.
  const lc = liveCounts(live);
  const placed = segs.reduce((x, g) => x + (g.place === 'notplaced' ? 0 : (lc as Record<string, number>)[camel(g.place)]), 0);
  const n = (p: Place) => (liveOn ? (p === 'notplaced' ? total - placed : (lc as Record<string, number>)[camel(p)]) : (COUNTS as Record<string, number>)[camel(p)]);
  const labelOf = (g: { place: Place; label: string }) => (liveOn && g.place === 'notplaced' ? 'Not placed yet' : g.label);
  const jump = (p: Place) => {
    const left: Partial<Record<Place, LeftTab>> = { left: 'left', none: 'none', 'c-not': 'not', notplaced: 'placed' };
    if (p === 'parts' || p === 'c-parts') { setOpen(open === p ? null : p); return; }
    if (p === 'whole' || p === 'c-whole') setView({ t: 'whole' });
    else if (p === 'sending') setView({ t: 'sending' });
    else if (left[p]) { setLeftTab(left[p]!); setView({ t: 'left' }); }
  };
  const parts = page.parts.filter((p) => (open === 'c-parts' ? p.criteria.length : p.items.length) > 0);
  return (
    <div className={s.barBlock}>
      <div className={s.barTitle}><b>{title}</b><span>{total}</span></div>
      <div className={s.bar} role="group" aria-label={title}>
        {segs.filter((g) => n(g.place) > 0).map((g) => (
          <button key={g.place} type="button" className={`${s.seg} ${s[g.tone]}`} style={{ flexGrow: n(g.place) }} aria-expanded={g.place === 'parts' || g.place === 'c-parts' ? open === g.place : undefined} aria-label={`${labelOf(g)}: ${n(g.place)}. Open`} onClick={() => jump(g.place)}>
            <b>{n(g.place)}</b><span>{labelOf(g)}</span>
          </button>
        ))}
      </div>
      {segs.some((g) => n(g.place) === 0) && <p className={s.zero}>{segs.filter((g) => n(g.place) === 0).map((g) => `${labelOf(g)} 0`).join(' · ')}</p>}
      {open && (
        <ul className={s.segList} aria-label={open === 'c-parts' ? 'Parts that score criteria' : 'Parts that answer items'}>
          {parts.map((p) => (
            <li key={p.key}><button type="button" className={s.textLink} onClick={() => goPlace(p.key)}>{sectionNo(p.key) ? `${sectionNo(p.key)}. ` : ''}{cleanTitle(p.title)}</button><span>{open === 'c-parts' ? p.criteria.length : p.items.length}</span></li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** The sub-sections the outline made: for each split part, its count and a link to each sub-section. While drafting, a part shows once its plan has arrived. */
function SubSections() {
  const { live, liveOn, goPlace, goSub } = useO();
  const split = page.parts.map((p) => ({ p, sp: splitFor(live, liveOn, p) })).filter((x) => x.sp);
  const total = split.reduce((n, x) => n + x.sp!.subs.length, 0);
  return (
    <section className={s.where} aria-label="Sub-sections">
      <div className={s.barTitle}><b>Sub-sections</b><span>{total}</span></div>
      <p className={s.muted}>{split.length ? `${split.length} ${liveOn ? 'parts planned so far are' : `of ${page.parts.length} parts are`} split. The buyer's parts stay as they are; sub-sections inside them are the only structure the assistant adds.` : 'No part is split yet: each part is planned first.'}</p>
      <ul className={s.subSum}>
        {split.map(({ p, sp }) => (
          <li key={p.key}>
            <div className={s.subSumHead}>
              <button type="button" className={s.textLink} onClick={() => goPlace(p.key)}>{sectionNo(p.key) ? `${sectionNo(p.key)}. ` : ''}{cleanTitle(p.title)}</button>
              <span>{sp!.subs.length} sub-sections</span>
            </div>
            <ul className={s.subSumList} aria-label={`Sub-sections of ${cleanTitle(p.title)}`}>
              {sp!.subs.map((x) => <li key={x.id}><span>{x.no}</span><button type="button" className={s.textLink} onClick={() => goSub(p.key, x.i)}>{x.title}</button><span>{x.n} {x.n === 1 ? 'item' : 'items'}</span></li>)}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Summary() {
  const { liveOn } = useO();
  return (
    <div aria-label="Summary">
      <h2 className={s.viewTitle}>Summary</h2>
      <p className={s.viewSub}>{liveOn ? 'Nothing disappears: watch every item find its place.' : 'Where every item went. Nothing disappears silently: every item has a place or a reason.'}</p>
      <Due />
      <section className={s.where} aria-label="Where every item went">
        <Bar title="Items" total={ITEM_TOTAL} segs={SEGMENTS} />
        <Bar title="Criteria" total={CRIT_TOTAL} segs={liveOn ? [...CRIT, { place: 'notplaced', label: 'Not placed', tone: 'segF' }] : CRIT} />
      </section>
      <SubSections />
    </div>
  );
}
