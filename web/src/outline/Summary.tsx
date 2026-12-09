// Where every item went: two bars (items, criteria) whose segments open the view that holds those items.
import { useState } from 'react';
import { countsLine } from '../lib/outlineView';
import { cleanTitle, dueLine, summaryBars, type Bar, type Place, type Segment, type View } from '../lib/outlinePageView';
import { splitOf, subsWord } from '../lib/outlineSubs';
import { useO } from './ctx';
import { repairCounts } from './Fixed';
import styles from './outline.module.css';

const TONE: Record<Place, string> = {
  parts: styles.segA, whole: styles.segB, group: styles.segC, sending: styles.segC, left: styles.segD, none: styles.segE, notplaced: styles.segF,
  'c-parts': styles.segA, 'c-whole': styles.segB, 'c-not': styles.segE,
};
const OPENS_PARTS: Place[] = ['parts', 'c-parts', 'group'];
const LEFT_TAB: Partial<Record<Place, 'left' | 'none' | 'not' | 'placed'>> = { left: 'left', none: 'none', 'c-not': 'not', notplaced: 'placed' };

/** The view a segment opens (not for the segments that list parts). */
function viewOfSegment(p: Place): View {
  const tab = LEFT_TAB[p];
  if (tab) return { t: 'left', tab };
  return p === 'sending' ? { t: 'sending' } : { t: 'whole' };
}

/** The parts a "parts" segment is made of, each a link, with how many items of the segment sit there. */
function PartList({ place }: { place: Place }) {
  const { o, go } = useO();
  const rows = place === 'group'
    ? o.groups.map((g) => ({ key: g.key, first: o.parts.find((p) => p.group === g.key)?.key, title: g.title, n: g.rules.length }))
    : o.parts.map((p) => ({ key: p.key, first: p.key, title: cleanTitle(p.title), n: place === 'c-parts' ? p.criteria.length : p.items.length }));
  return (
    <ul className={styles.segList} aria-label={place === 'c-parts' ? 'Parts that score criteria' : place === 'group' ? 'Volumes with rules' : 'Parts that answer items'}>
      {rows.filter((r) => r.n > 0 && r.first).map((r) => (
        <li key={r.key}><button type="button" className={styles.textLink} onClick={() => go({ t: 'part', key: r.first as string })}>{r.title}</button><span>{r.n}</span></li>
      ))}
    </ul>
  );
}

function SegmentButton({ g, open, toggle }: { g: Segment; open: boolean; toggle: () => void }) {
  const { go } = useO();
  const lists = OPENS_PARTS.includes(g.place);
  return (
    <button type="button" className={`${styles.seg} ${TONE[g.place]}`} ref={(el) => el?.style.setProperty('--n', String(g.n))} aria-expanded={lists ? open : undefined} aria-label={`${g.label}: ${g.n}. Open`} onClick={() => (lists ? toggle() : go(viewOfSegment(g.place)))}>
      <b>{g.n}</b><span>{g.label}</span>
    </button>
  );
}

function BarView({ bar }: { bar: Bar }) {
  const [open, setOpen] = useState<Place | null>(null);
  const shown = bar.segments.filter((g) => g.n > 0);
  const zero = bar.segments.filter((g) => g.n === 0);
  return (
    <div>
      <div className={styles.barTitle}><b>{bar.title}</b><span>{bar.total}</span></div>
      <div className={styles.bar} role="group" aria-label={bar.title}>
        {shown.map((g) => <SegmentButton key={g.place} g={g} open={open === g.place} toggle={() => setOpen(open === g.place ? null : g.place)} />)}
      </div>
      {zero.length > 0 && <p className={styles.zero}>{zero.map((g) => `${g.label} 0`).join(' · ')}</p>}
      {open && <PartList place={open} />}
    </div>
  );
}

/** The sub-sections the outline made: each split part with its groups and their item counts, each a link to its place on the part's page. */
function SubSections() {
  const { o, numbers, go, goSub } = useO();
  const split = o.parts.map((p) => ({ p, sp: splitOf(p, numbers[p.key] ?? 0) })).filter((x) => x.sp);
  const total = split.reduce((n, x) => n + x.sp!.subs.length, 0);
  return (
    <section className={styles.where} aria-label="Sub-sections">
      <div>
        <div className={styles.barTitle}><b>Sub-sections</b><span>{total}</span></div>
        <p className={styles.muted}>
          {split.length ? `${split.length} of ${o.parts.length} parts are split. The buyer's parts stay as they are; sub-sections inside them are the only structure the assistant adds.` : 'No part is split.'}
        </p>
        <ul className={styles.subSum}>
          {split.map(({ p, sp }) => (
            <li key={p.key}>
              <div className={styles.subSumHead}>
                <button type="button" className={styles.textLink} onClick={() => go({ t: 'part', key: p.key })}>{numbers[p.key] ? `${numbers[p.key]}. ` : ''}{cleanTitle(p.title)}</button>
                <span>{subsWord(sp!.subs.length)}</span>
              </div>
              <ul className={styles.subSumList} aria-label={`Sub-sections of ${cleanTitle(p.title)}`}>
                {sp!.subs.map((x) => <li key={x.id}><span>{x.no}</span><button type="button" className={styles.textLink} onClick={() => goSub(p.key, x.i)}>{x.title}</button><span>{x.n} {x.n === 1 ? 'item' : 'items'}</span></li>)}
              </ul>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Summary() {
  const { o, index, run, go } = useO();
  const bars = summaryBars(index);
  const c = repairCounts(o.repair.findings);
  return (
    <div aria-label="Summary">
      <h2 className={styles.viewTitle}>Summary</h2>
      <p className={styles.viewSub}>Where every item went. Nothing disappears silently: every item has a place or a reason.</p>
      <p className={styles.due}>{countsLine(o.counts)}</p>
      {o.due && <p className={styles.due}>{dueLine(o.due)}</p>}
      {!run && (c.fixed > 0 || c.forYou > 0) && (
        <p className={styles.due}>While drafting I fixed {c.fixed} {c.fixed === 1 ? 'thing' : 'things'} and left {c.forYou} for you. <button type="button" className={styles.textLink} onClick={() => go({ t: 'fixed' })}>See what I fixed</button></p>
      )}
      <section className={styles.where} aria-label="Where every item went">
        <BarView bar={bars.items} />
        <BarView bar={bars.criteria} />
      </section>
      <SubSections />
    </div>
  );
}
