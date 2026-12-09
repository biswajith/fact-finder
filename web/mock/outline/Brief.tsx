import { useReducer, useState, type ReactNode } from 'react';
import { Spark } from '../assistant/ai';
import { daysTo, dayLabel } from '../assistant/bids';
import { Chips, ConflictMark, KindIcon, LabelChip, LabelList, PlaceLink, Proposed, Section, TypeBadge } from './Chips';
import { useO, type LeftTab } from './ctx';
import { Instructions } from './Compose';
import { Needs } from './Needs';
import { Drafting, Say, Spin } from './Drafting';
import { VisualDrafting } from './VisualDrafting';
import { useSplit } from './subs';
import { fixedOn, fixingOf, itemsOf, lastBeat, noteOf, partPhase } from './replay';
import { Summary } from './Summary';
import { headlineOf } from './headlines';
import { KIND_NAME, cleanTitle, coverage, conflictsOfPart, page, partByKey, placeTitle, pointText, sectionNo, short, type Item, type Part, type Point } from './data';
import s from './outline.module.css';

const ticked = new Set<string>();
function useTicks() {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  return { has: (k: string) => ticked.has(k), toggle: (k: string) => { if (ticked.has(k)) ticked.delete(k); else ticked.add(k); bump(); } };
}

/** A long text cut to about `n` characters with a "more" that opens all of it. */
export function More({ text, n = 110 }: { text: string; n?: number }) {
  const [open, setOpen] = useState(false);
  if (text.length <= n) return <>{text}</>;
  return <>{open ? text : short(text, n)} <button type="button" className={s.moreBtn} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'less' : 'more'}</button></>;
}

const norm = (x: string) => x.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

function Guidance() {
  return <span className={s.hint} title="Has guidance on what to say" role="img" aria-label="has guidance"><svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" /></svg></span>;
}

/** One item's line: label, its words on one line; a click opens the full text, what to say and the reason. The row below it (children) stays visible. */
export function ItemBody({ item, showWhere, extra, children, lines = 1 }: { item: Item; showWhere?: boolean; extra?: ReactNode; children?: ReactNode; lines?: number }) {
  const { flash } = useO();
  const [open, setOpen] = useState(false);
  return (
    <div id={`item-${item.label}`} className={s.itemRow} data-flash={flash === item.label}>
      <div className={s.itemLine}>
        <LabelChip label={item.label} />
        <button type="button" className={s.itemText} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of ${item.label}`} onClick={() => setOpen(!open)}>
          <span className={open ? undefined : s.clamp} style={open ? undefined : { WebkitLineClamp: lines }}>{item.text}</span>
        </button>
        {!open && item.say && !item.nothing_to_write && <Guidance />}
        {item.list !== 'requirement' && <TypeBadge item={item} />}
        {item.same_as && <span className={s.note}>same as {item.same_as}</span>}
        <ConflictMark label={item.label} />
        {extra}
      </div>
      {open && (
        <div className={s.itemOpen}>
          {item.nothing_to_write ? <p><b>Nothing to write.</b> {item.say}</p> : item.say ? <p><b>What to say</b> {item.say}</p> : null}
          {item.reason && <p className={s.muted}>Reason: {item.reason}</p>}
          {showWhere && item.places.length > 0 && <p className={s.muted}>In: {item.places.map((k) => placeTitle(k)).join(' · ')}</p>}
        </div>
      )}
      {children}
    </div>
  );
}

export function ItemRow(p: { item: Item; showWhere?: boolean; extra?: ReactNode }) {
  const { liveOn } = useO();
  return <li className={s.itemLi} data-live={liveOn || undefined}><ItemBody {...p} /></li>;
}

/** One must-show point: its headline and a quiet line of labels; open for the full words. */
function PointRow({ part, m, i, open, toggle }: { part: Part; m: Point; i: number; open: boolean; toggle: () => void }) {
  const head = headlineOf(part.key, i, pointText(m));
  const ls = open ? m.labels : m.labels.slice(0, 6);
  return (
    <li>
      <span className={s.pointNo}>{i + 1}</span>
      <div className={s.pointBody}>
        <button type="button" className={s.pointHead} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of point ${i + 1}: ${head}`} onClick={toggle}>
          <span className={s.caret} data-open={open} aria-hidden>▸</span><span>{head}</span>
        </button>
        {open && <p className={s.pointFull}>{pointText(m)}</p>}
        {m.labels.length > 0 && (
          <p className={s.pointSub}><Chips labels={ls} />{!open && m.labels.length > ls.length && <span>+{m.labels.length - ls.length} more · </span>}<span>{m.labels.length} {m.labels.length === 1 ? 'item' : 'items'}</span></p>
        )}
      </div>
    </li>
  );
}

function PointBlock({ part, pending }: { part: Part; pending?: boolean }) {
  const cov = coverage(part);
  const [showMissing, setShowMissing] = useState(false);
  const pts = part.plan.must_show;
  const [open, setOpen] = useState<number[]>([]);
  const all = pts.length > 0 && open.length === pts.length;
  const flip = (i: number) => setOpen((o) => (o.includes(i) ? o.filter((x) => x !== i) : [...o, i]));
  if (pending) {
    return (
      <section className={s.hero} aria-label="Must show">
        <h3 className={s.h3}>Must show<span className={s.byAi}><Spark size={11} />written by the assistant</span></h3>
        <div className={s.shimmer} role="status"><Spark size={14} />Must show: being written…</div>
      </section>
    );
  }
  return (
    <section className={s.hero} aria-label="Must show">
      <h3 className={s.h3}>Must show<span className={s.count}>{pts.length}</span><span className={s.byAi}><Spark size={11} />written by the assistant</span><span className={s.grow} />
        {pts.length > 1 && <button type="button" className={s.linkBtn} onClick={() => setOpen(all ? [] : pts.map((_, i) => i))}>{all ? 'Collapse all' : 'Expand all'}</button>}
      </h3>
      {pts.length === 0 && <p className={s.muted}>The assistant listed no points for this part.</p>}
      <ol className={s.points}>
        {pts.map((m, i) => <PointRow key={`${part.key}:${i}`} part={part} m={m} i={i} open={open.includes(i)} toggle={() => flip(i)} />)}
      </ol>
      {part.items.length > 0 && (
        <p className={s.coverLine}>
          Covers {cov.inPoint.length} of {part.items.length} items answered here.
          {cov.missing.length > 0 && <> <button type="button" className={s.linkBtn} aria-expanded={showMissing} onClick={() => setShowMissing(!showMissing)}>{showMissing ? 'Hide' : 'Show'} the {cov.missing.length} not covered by any point</button></>}
        </p>
      )}
      {showMissing && <ul className={s.items} aria-label="Items no point covers">{cov.missing.map((i) => <ItemRow key={i.label} item={i} />)}</ul>}
    </section>
  );
}

/** One group of the items list: a heading and its items. A sub-section's block is what the left list scrolls to. */
function ItemGroup({ id, no, title, proposed, entries }: { id: string; no?: string; title: string; proposed?: boolean; entries: { item: Item; also: boolean }[] }) {
  const { subFlash } = useO();
  return (
    <section id={id} className={s.subBlock} aria-labelledby={`${id}-h`} data-flash={subFlash?.id === id}>
      <h3 id={`${id}-h`} className={s.subHead}>{no && <span className={s.subNo}>{no}</span>}{title}{proposed && <Proposed title="Proposed sub-section: not a heading of the buyer's" />}<span className={s.count}>{entries.length}</span></h3>
      <ul className={s.items}>
        {entries.map((e) => (e.also
          ? <li key={e.item.label} className={s.itemLi}><ItemBody item={e.item} extra={<span className={s.alsoAt}><span className={s.muted}>answered at</span> <PlaceLink k={e.item.main} label={e.item.label} /></span>} /></li>
          : <ItemRow key={e.item.label} item={e.item} />))}
      </ul>
      {entries.length === 0 && <p className={s.muted}>No item of this part is listed in it.</p>}
    </section>
  );
}

/** The items a part answers. A split part has them in groups: for the whole part, one block per sub-section, and a last block for any item in neither. */
function Items({ part, pending }: { part: Part; pending?: boolean }) {
  const [q, setQ] = useState('');
  const sp = useSplit(part);
  const t = q.trim().toLowerCase();
  const hit = (i: Item) => !t || i.label.toLowerCase().includes(t) || i.text.toLowerCase().includes(t);
  const rows = part.items.filter(hit);
  const keep = (es: { item: Item; also: boolean }[]) => es.filter((e) => hit(e.item));
  return (
    <Section title="Items answered here" count={part.items.length} aside={part.items.length > 8 ? <input className={s.mini} type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter" aria-label="Filter the items answered here" /> : undefined}>
      {part.items.length === 0 && <p className={s.muted}>{pending ? 'Items appear here as the assistant places them.' : 'No item is answered in full here.'}</p>}
      {part.items.length > 0 && rows.length === 0 && <p className={s.muted}>No item matches.</p>}
      {sp ? (
        <>
          {keep(sp.whole).length > 0 && <ItemGroup id={`whole-${part.key}`} title="For the whole part" entries={keep(sp.whole)} />}
          {sp.subs.filter((x) => !t || keep(x.entries).length > 0).map((x) => <ItemGroup key={x.id} id={x.id} no={x.no} title={x.title} proposed={x.proposed} entries={keep(x.entries)} />)}
          {sp.rest.filter(hit).length > 0 && <ItemGroup id={`rest-${part.key}`} title="Not in a sub-section" entries={sp.rest.filter(hit).map((item) => ({ item, also: false }))} />}
        </>
      ) : <ul className={s.items}>{rows.map((i) => <ItemRow key={i.label} item={i} />)}</ul>}
    </Section>
  );
}

/** Under the part header: whether the part is split into sub-sections, and why. */
function SplitLine({ part }: { part: Part }) {
  const sp = part.plan.split;
  const n = sp.subsections.length;
  if (n === 0 && !sp.reason) return null;
  if (n === 0) return <p className={s.splitLine} data-none><b>Not split.</b> <More text={sp.reason} n={150} /></p>;
  return <p className={s.splitLine}><b>Split into {n} sub-section{n === 1 ? '' : 's'}.</b> <More text={sp.reason} n={150} /></p>;
}

function RiskRow({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  return <li><button type="button" className={s.riskBtn} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full risk`} onClick={() => setOpen(!open)}><span className={open ? undefined : s.clamp}>{text}</span></button></li>;
}

function Faults({ list }: { list: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <section className={s.faultBlock} aria-label="Checks failed">
      <button type="button" className={s.linkBtn} aria-expanded={open} onClick={() => setOpen(!open)}>{list.length} {list.length === 1 ? 'check' : 'checks'} failed {open ? '▾' : '▸'}</button>
      {open && <ul className={s.faults}>{list.map((f) => <li key={f}>{f}</li>)}</ul>}
    </section>
  );
}

/** While a fix touches this part: a slim line at the top, "Being fixed" and then "Fixed". */
function FixBanner({ partKey }: { partKey: string }) {
  const { live, liveOn } = useO();
  if (!liveOn || live.mode !== 'full') return null;
  const f = fixingOf(live, partKey) ?? fixedOn(live, partKey).slice(-1)[0];
  if (!f) return null;
  const done = f.state === 'fixed';
  const b = lastBeat(f);
  return (
    <div className={s.fixBanner} data-done={done || undefined} role="status" aria-label={done ? 'Fixed' : 'Being fixed'}>
      {done ? <span className={s.tick} aria-hidden>✓</span> : <Spin />}<b>{done ? 'Fixed:' : 'Being fixed:'}</b><span><Say text={b.text} /></span>
    </div>
  );
}

const lead = (t: string) => { const m = /^(Fixed while drafting:)\s*(.*)$/.exec(t); return m ? [m[1], m[2]] : ['', t]; };

/** After a run: what was fixed on this part while drafting. */
function FixNotes({ partKey }: { partKey: string }) {
  const { live, liveOn } = useO();
  if (liveOn) return null;
  const fs = fixedOn(live, partKey);
  if (!fs.length) return null;
  return <>{fs.map((f) => <p key={f.id} className={s.fixNote}><span aria-hidden>✦</span><span>{lead(noteOf(f, partKey)).map((x, i) => (i ? <Say key={i} text={x} /> : x && <b key={i}>{x} </b>))}</span></p>)}</>;
}

function PartBrief({ part, pending }: { part: Part; pending?: boolean }) {
  const { setView } = useO();
  const i = page.parts.findIndex((p) => p.key === part.key);
  const prev = page.parts[i - 1], next = page.parts[i + 1];
  const split = useSplit(part);
  const alsoLeft = split ? part.also.filter((a) => !split.placed.has(a.label)) : part.also;
  const cs = conflictsOfPart(part.key);
  const no = sectionNo(part.key);
  return (
    <article aria-label={`${part.key}: ${cleanTitle(part.title)}`}>
      <FixBanner partKey={part.key} />
      <header className={s.partHead}>
        <p className={s.partTop}>
          <KindIcon kind={part.kind} />{no ? `Part ${no}` : KIND_NAME[part.kind]} · {part.key}
          {part.proposed && <span className={s.byAi}><Spark size={11} />proposed by the assistant</span>}
        </p>
        <h2 className={s.partTitle}>{cleanTitle(part.title)}</h2>
        <FixNotes partKey={part.key} />
        {part.limit && <p className={s.meta}><b>Limit</b> {part.limit}</p>}
        {part.criteria.length > 0 && <p className={s.meta}><b>Scored under</b> <LabelList labels={part.criteria.map((c) => c.label)} /></p>}
        {part.purpose && <p className={s.meta}><b>What it is for</b> <More text={part.purpose} n={140} /></p>}
        {part.plan.what_it_is && norm(part.plan.what_it_is) !== norm(part.title) && <p className={s.meta}><b>What it is</b> <More text={part.plan.what_it_is} n={140} /></p>}
        {part.guidance.length > 0 && <p className={s.meta}><b>Your instructions for it</b> {part.guidance.map((g) => `${g.id}: ${g.words}`).join('; ')}</p>}
        {cs.length > 0 && <p className={s.meta} data-warn><b>Open {cs.length > 1 ? 'conflicts' : 'conflict'}</b> {cs.map((c, k) => <span key={c.id}>{k > 0 && ' · '}<More text={c.title} n={90} /></span>)}</p>}
        {part.returned_as.map((r) => <p key={r.name} className={s.meta}><b>Returned as {r.name}</b> <More text={`${r.purpose} ${r.why}`.trim()} n={110} /></p>)}
        {part.buyer_words && <blockquote className={s.quote}><span>The buyer's words</span><More text={part.buyer_words} n={150} /></blockquote>}
      </header>

      <SplitLine part={part} />
      <PointBlock part={part} pending={pending} />
      <Items part={part} pending={pending} />

      {alsoLeft.length > 0 && (
        <Section title="Also mentioned here" count={alsoLeft.length}>
          <ul className={s.also}>
            {alsoLeft.map((a) => (
              <li key={a.label}><ItemBody item={a} extra={<span className={s.alsoAt}><span className={s.muted}>answered at</span> <PlaceLink k={a.main} label={a.label} /></span>} /></li>
            ))}
          </ul>
        </Section>
      )}

      {!pending && part.plan.risks.length > 0 && (
        <section className={s.risks} aria-label="Risks" role="note">
          <h3>Risks</h3>
          <ul>{part.plan.risks.map((r) => <RiskRow key={r} text={r} />)}</ul>
        </section>
      )}
      {!pending && part.plan_faults.length > 0 && (
<Faults list={part.plan_faults} />
      )}

      <footer className={s.pager}>
        {prev ? <button type="button" onClick={() => setView({ t: 'part', key: prev.key })} aria-label={`Previous part: ${cleanTitle(prev.title)}`}><small>← Previous</small><span>{cleanTitle(prev.title)}</span></button> : <span />}
        {next ? <button type="button" data-next onClick={() => setView({ t: 'part', key: next.key })} aria-label={`Next part: ${cleanTitle(next.title)}`}><small>Next →</small><span>{cleanTitle(next.title)}</span></button> : <span />}
      </footer>
    </article>
  );
}

function Plain({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return <article aria-label={title}><header className={s.partHead}><h2 className={s.partTitle}>{title}</h2>{sub && <p className={s.viewSub}>{sub}</p>}</header>{children}</article>;
}

function Simple({ items: all, empty }: { items: Item[]; empty: string }) {
  const { has } = useO();
  const items = all.filter((i) => has(i.label));
  if (!items.length) return <p className={s.muted}>{empty}</p>;
  return <ul className={s.items}>{items.map((i) => <ItemRow key={i.label} item={i} showWhere />)}</ul>;
}

function WholeView() {
  const { has } = useO();
  const nw = page.whole.filter((i) => has(i.label)).length, nc = page.whole_criteria.filter((i) => has(i.label)).length;
  return (
    <Plain title="Whole response" sub="Items that apply to the response as a whole, and criteria scored across all of it. They belong to no single part.">
      <Section title="Applies to the whole response" count={nw}><Simple items={page.whole} empty="Nothing applies to the whole response." /></Section>
      <Section title="Scored across the whole response" count={nc}><Simple items={page.whole_criteria} empty="No criterion is scored across the whole response." /></Section>
    </Plain>
  );
}

function SendingView() {
  const t = useTicks();
  const { setView, has } = useO();
  const sending = page.sending.filter((i) => has(i.label));
  const iso = page.due.value.slice(0, 10);
  const d = daysTo(iso);
  const returned = page.parts.filter((p) => p.kind !== 'section' || p.returned_as.length);
  return (
    <Plain title="Packaging and sending" sub="How the response goes to the buyer, and everything the buyer wants returned.">
      <section className={s.dueCard} aria-label="Due"><b>Due {dayLabel(iso)}{page.due.value.length > 10 ? `, ${page.due.value.slice(11)}` : ''}</b><span>{d >= 0 ? `in ${d} days` : `passed ${-d} days ago`}</span><small>{page.due.doc ? `Source: ${page.due.doc}` : `Source: ${page.due.source}`}</small></section>
      <Section title="Sending" count={sending.length}>
        <ul className={s.sendList}>
          {sending.map((i) => (
            <li key={i.label}><label className={s.check}><input type="checkbox" checked={t.has(i.label)} onChange={() => t.toggle(i.label)} aria-label={`${i.label} done`} /><span aria-hidden /></label>
              <div className={s.sendBody}><ItemBody item={i} /></div></li>
          ))}
        </ul>
        {!sending.length && <p className={s.muted}>No sending item.</p>}
      </Section>
      <Section title="Forms and attachments the buyer wants returned" count={returned.length}>
        <ul className={s.retList}>
          {returned.map((p) => (
            <li key={p.key}>
              <span className={s.kind}><KindIcon kind={p.kind} size={16} /></span>
              <div className={s.retBody}>
                <div className={s.retTitle}><b>{p.key}</b> {cleanTitle(p.title)} {p.proposed && <Proposed />}<span className={s.note}>{KIND_NAME[p.kind]}</span></div>
                {p.returned_as.length > 0 ? p.returned_as.map((r) => <p key={r.name} className={s.meta}><b>{r.name}.</b> {r.purpose}</p>) : <p className={s.muted}>{p.purpose || 'The buyer names no file for it.'}</p>}
                {p.limit && <p className={s.muted}>Limit: {p.limit}</p>}
              </div>
              <button type="button" className={s.linkBtn} onClick={() => setView({ t: 'part', key: p.key })} aria-label={`Open ${cleanTitle(p.title)}`}>Open</button>
            </li>
          ))}
        </ul>
      </Section>
    </Plain>
  );
}

const TABS: { k: LeftTab; label: string; items: () => Item[]; why: string }[] = [
  { k: 'left', label: 'Left out', items: () => page.left_out, why: 'You decide whether each one stays out of the response.' },
  { k: 'none', label: 'Needs no response', items: () => page.no_response, why: 'Nothing to write for these: each has its reason.' },
  { k: 'not', label: 'Not scoring criteria', items: () => page.not_criteria, why: 'They look like criteria but do not score the response.' },
  { k: 'placed', label: 'Not placed', items: () => page.not_placed, why: 'Items the assistant could not place yet.' },
];

function LeftView() {
  const { leftTab, setLeftTab, decided, decide, has } = useO();
  const tab = TABS.find((x) => x.k === leftTab) ?? TABS[0];
  const items = tab.items().filter((i) => has(i.label));
  return (
    <Plain title="Left out and not criteria" sub="Everything that is not in a part, with the reason it is not.">
      <div className={s.tabs} role="tablist" aria-label="Lists">
        {TABS.map((x) => <button key={x.k} type="button" role="tab" aria-selected={x.k === leftTab} onClick={() => setLeftTab(x.k)}>{x.label}<span className={s.count}>{x.items().filter((i) => has(i.label)).length}</span></button>)}
      </div>
      <p className={s.muted}>{tab.why}</p>
      {items.length === 0 && <p className={s.empty}>Nothing here.</p>}
      <ul className={s.reasonList}>
        {items.map((i) => (
          <li key={i.label}>
            <ItemBody item={i} extra={null}>
              {tab.k === 'left' && (
                <div className={s.qBtns}>
                  {decided[i.label]
                    ? <><span className={s.tick}>✓</span> {decided[i.label] === 'kept' ? 'Kept out' : 'Put back (the assistant will place it)'}<button type="button" className={s.linkBtn} onClick={() => decide(i.label, null)} aria-label={`Undo the decision on ${i.label}`}>Undo</button></>
                    : <><button type="button" className={s.opt} onClick={() => decide(i.label, 'kept')} aria-label={`Keep ${i.label} out`}>Keep out</button><button type="button" className={s.opt} onClick={() => decide(i.label, 'back')} aria-label={`Put ${i.label} back`}>Put back</button></>}
                </div>
              )}
            </ItemBody>
          </li>
        ))}
      </ul>
    </Plain>
  );
}

/** The progress screen: the visual one or today's text one, by the switch in the mock bar. */
function Progress() {
  const { visual } = useO();
  return visual ? <VisualDrafting /> : <Drafting />;
}

export function Centre() {
  const { view, live, liveOn, has } = useO();
  if (view.t === 'drafting') return live.status === 'idle' ? <Needs /> : <Progress />;
  if (view.t === 'needs') return <Needs />;
  if (view.t === 'summary') return <Summary />;
  if (view.t === 'instr') return <Instructions />;
  if (view.t === 'whole') return <WholeView />;
  if (view.t === 'sending') return <SendingView />;
  if (view.t === 'left') return <LeftView />;
  const p = partByKey(view.key);
  if (!p) return null;
  if (liveOn) {
    // While drafting: a part not sent yet is not here; a part still placing or being written shows what has arrived.
    if (!live.rows.some((r) => r.key === p.key)) return <Progress />;
    if (partPhase(live, p.key) !== 'ready') {
      const written = !!live.written[p.key];
      const part: Part = { ...p, items: itemsOf(live, p.key), also: [], criteria: p.criteria.filter((c) => has(c.label)), plan_faults: [],
        plan: written ? p.plan : { ...p.plan, must_show: [], risks: [], split: { decision: '', reason: '', at_part_level: [], subsections: [] } } };
      return <PartBrief part={part} pending={!written} key={p.key} />;
    }
  }
  return <PartBrief part={p} key={p.key} />;
}
