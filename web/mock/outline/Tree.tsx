import { useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Spark } from '../assistant/ai';
import { useO, type View } from './ctx';
import { Spin } from './Drafting';
import { BEAT_NAME, fixingOf, type LiveState, isCrit, lastBeat, liveCountOf, madeLine, nowBeat, partPhase, plain, stepLine, type PartPhase } from './replay';
import { cleanTitle, conflictsOfPart, index, page, partByKey, placeTitle, sectionNo, short, statusOf, type Part, type Sub } from './data';
import { splitFor, useSplit } from './subs';
import s from './outline.module.css';

const made = new Date(page.created).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

function Row({ on, onClick, label, n, children }: { on: boolean; onClick: () => void; label: string; n?: ReactNode; children: ReactNode }) {
  return (
    <button type="button" data-nav className={s.navRow} aria-current={on ? 'true' : undefined} aria-label={label} onClick={onClick}>
      {children}{n !== undefined && <span key={typeof n === 'number' ? n : undefined} className={s.navN} data-bump={typeof n === 'number' || undefined}>{n}</span>}
    </button>
  );
}

const TAG: Record<PartPhase, string> = { waiting: 'waiting', placing: 'placing', placed: 'placed', writing: 'writing', ready: '' };

/** The child rows of a split part: one button per sub-section ("3.1 Title", with its item count and a mark when the assistant made it up). */
function SubRows({ p, subs }: { p: Part; subs: Sub[] }) {
  const { goSub } = useO();
  return (
    <ul className={s.subNav} aria-label={`Sub-sections of ${cleanTitle(p.title)}`}>
      {subs.map((x) => (
        <li key={x.id}>
          <button type="button" data-nav className={s.subRow} aria-label={`${x.no} ${x.title}, ${x.n} ${x.n === 1 ? 'item' : 'items'}${x.proposed ? ', proposed' : ''}`} onClick={() => goSub(p.key, x.i)}>
            <span className={s.subNo}>{x.no}</span>
            <span className={s.navTitle}>{x.title}{x.proposed && <span className={s.subMark} title="Proposed by the assistant: not a heading of the buyer's" aria-hidden><Spark size={10} /></span>}</span>
            <span className={s.navN}>{x.n}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** One part in the list. A split part has a caret; its sub-sections show while the part is open, or when the caret opens them. While finding, only the sub-sections that match show. */
function PartRow({ p, no, ph, find, over, toggle }: { p: Part; no: number; ph: PartPhase; find?: string; over?: boolean; toggle: (key: string, now: boolean | undefined) => void }) {
  const { view, setView, mode, live, liveOn } = useO();
  const on = mode === 'brief' && view.t === 'part' && view.key === p.key;
  const warn = conflictsOfPart(p.key).length;
  const title = cleanTitle(p.title);
  const n = liveOn ? liveCountOf(live, p.key) : p.items.length;
  const flash = liveOn ? live.flash[p.key] : 0;
  const fx = liveOn && live.mode === 'full' ? fixingOf(live, p.key) : undefined;
  const split = useSplit(p);
  const shown = find ? split?.subs.filter((x) => x.title.toLowerCase().includes(find)) ?? [] : (over ?? on) ? split?.subs ?? [] : [];
  const expanded = !!find || (over ?? on);
  return (
    <li data-key={p.key} data-live={liveOn || undefined} data-ph={liveOn ? ph : undefined} data-fixing={fx ? '' : undefined}>
      <div className={s.partLine}>
        <Row on={on} onClick={() => { setView({ t: 'part', key: p.key }); toggle(p.key, undefined); }} label={`${no ? `${no}. ` : ''}${title}, ${n} items${split ? `, ${split.subs.length} sub-sections` : ''}${liveOn && TAG[ph] ? `, ${TAG[ph]}` : ''}${fx ? ', being fixed' : ''}${warn ? ', has an open conflict' : ''}${p.proposed ? ', proposed by the assistant' : ''}`}
          n={<>{fx && <i className={s.fixDot} title={`Being fixed: ${plain(lastBeat(fx).text)}`} role="img" aria-label="being fixed" />}{warn > 0 && <i className={s.warnDot} title={`${warn} open conflict${warn > 1 ? 's' : ''}`} />}
            {liveOn && ph === 'waiting' ? <em className={s.tag}>waiting</em> : <>{liveOn && ph === 'writing' && <Spin />}<span className={s.cnt} data-ph={ph}>{n}</span></>}</>}>
          <span className={s.navNo}>{no || ''}</span>
          <span className={s.navTitle}>{p.proposed && <span className={s.ai} title="Proposed by the assistant"><Spark size={11} /></span>}{title}</span>
        </Row>
        {split && !find
          ? <button type="button" data-nav className={s.navCaret} data-open={expanded} aria-expanded={expanded} aria-label={`${expanded ? 'Hide' : 'Show'} the ${split.subs.length} sub-sections of ${title}`} onClick={() => toggle(p.key, !expanded)}><span aria-hidden>▸</span></button>
          : <span className={s.navCaretGap} aria-hidden />}
      </div>
      {shown.length > 0 && <SubRows p={p} subs={shown} />}
      {flash ? <i key={flash} className={s.flashOv} aria-hidden /> : null}
    </li>
  );
}

/** The current line of "Drafting now": what is being fixed, else the step. */
function nowText(live: LiveState): string {
  const cur = nowBeat(live);
  return cur ? `${BEAT_NAME[cur.b.stage]}: ${plain(cur.b.text)}` : stepLine(live);
}

export function Tree() {
  const { view, setView, mode, setMode, q, setQ, setLeftTab, goPlace, needsTotal, instructions, live, liveOn, has, replay } = useO();
  const nav = useRef<HTMLElement>(null);
  // The caret of a split part: true or false once the user has chosen; until then the part is open when it is the one on the page.
  const [over, setOver] = useState<Record<string, boolean | undefined>>({});
  const toggle = (key: string, now: boolean | undefined) => setOver((o) => ({ ...o, [key]: now }));
  const row = (p: Part, no: number, find?: string) => <PartRow key={p.key} p={p} no={no} ph={partPhase(live, p.key)} find={find} over={over[p.key]} toggle={toggle} />;
  const t = q.trim().toLowerCase();
  // While drafting, the parts are the rows that have arrived, in the order they were last sent.
  const rows = useMemo(() => (liveOn ? live.rows.map((r) => partByKey(r.key)).filter((p): p is Part => !!p) : page.parts), [liveOn, live.rows]);
  const order = rows.map((p) => p.key).join();
  const numbers = useMemo(() => { const m: Record<string, number> = {}; rows.filter((p) => p.kind === 'section').forEach((p, i) => { m[p.key] = i + 1; }); return m; }, [rows]);
  const SECTIONS = rows.filter((p) => p.kind === 'section'), FORMS = rows.filter((p) => p.kind === 'form'), ATTACH = rows.filter((p) => p.kind === 'attachment');
  const prev = useRef<Record<string, number>>({});
  // A part that moved glides to its new place.
  useLayoutEffect(() => {
    const el = nav.current;
    if (!el) return;
    const next: Record<string, number> = {};
    el.querySelectorAll<HTMLElement>('li[data-key]').forEach((li) => {
      const top = li.getBoundingClientRect().top;
      next[li.dataset.key!] = top;
      const was = prev.current[li.dataset.key!];
      if (liveOn && was !== undefined && Math.abs(was - top) > 1 && !window.matchMedia('(prefers-reduced-motion: reduce)').matches && li.animate) {
        li.animate([{ transform: `translateY(${was - top}px)` }, { transform: 'none' }], { duration: 520, easing: 'cubic-bezier(.2,.7,.2,1)' });
      }
    });
    prev.current = next;
  }, [order, liveOn, mode]);
  const found = useMemo(() => {
    if (!t || mode === 'all') return null;
    const parts = rows.filter((p) => p.key.toLowerCase() === t || p.title.toLowerCase().includes(t) || splitFor(live, liveOn, p)?.subs.some((x) => x.title.toLowerCase().includes(t)));
    const items = Array.from(index.values()).filter((e) => has(e.item.label) && (e.item.label.toLowerCase() === t || (e.item.label.toLowerCase().startsWith(t) && /\d/.test(t)) || e.item.text.toLowerCase().includes(t)));
    return { parts, items };
  }, [t, mode, rows, has, live, liveOn]);
  const open = (label: string) => {
    const e = index.get(label)!;
    if (e.place === 'parts') goPlace(e.main, label);
    else if (e.place === 'whole' || e.place === 'c-whole') setView({ t: 'whole' });
    else if (e.place === 'sending') setView({ t: 'sending' });
    else if (e.place === 'left') { setLeftTab('left'); setView({ t: 'left' }); }
    else if (e.place === 'none') { setLeftTab('none'); setView({ t: 'left' }); }
    else if (e.place === 'c-not') { setLeftTab('not'); setView({ t: 'left' }); }
    else if (e.place === 'notplaced') { setLeftTab('placed'); setView({ t: 'left' }); }
    else if (e.place === 'c-parts') { const k = e.item.places.find((k) => partByKey(k)); if (k) goPlace(k, label); }
  };
  const n = (xs: { label: string }[]) => xs.filter((i) => has(i.label)).length;
  const lefts = n(page.left_out) + n(page.no_response) + n(page.not_criteria) + n(page.not_placed);
  const on = (v: View['t']) => mode === 'brief' && view.t === v;
  const nLive = instructions.filter((i) => i.state !== 'withdrawn').length;
  const keys = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    const all = Array.from(nav.current?.querySelectorAll<HTMLElement>('[data-nav], input[type=search]') ?? []);
    const at = all.indexOf(document.activeElement as HTMLElement);
    const next = all[Math.max(0, Math.min(all.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1)))];
    if (next) { e.preventDefault(); next.focus(); }
  };
  return (
    <nav className={s.nav} aria-label="Outline" ref={nav} onKeyDown={keys}>
      <div className={s.navHead}>
        <h1>Response outline</h1>
        <p>{live.status === 'running' ? 'Drafting now' : `Made ${live.status === 'done' ? 'just now' : made}`} · {liveOn ? Object.values(live.items).filter((x) => !isCrit(x.label)).length : page.counts.items} items</p>
        <div className={s.toggle} role="group" aria-label="View">
          <button type="button" aria-pressed={mode === 'brief'} onClick={() => setMode('brief')}>Brief</button>
          <button type="button" aria-pressed={mode === 'all'} onClick={() => setMode('all')}>All items</button>
        </div>
        <div className={s.find}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden><circle cx="7" cy="7" r="4.5" /><path d="M10.5 10.5L14 14" /></svg>
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={mode === 'all' ? 'Filter the table' : 'Find a part or item, e.g. R98'} aria-label="Find a part or an item" />
        </div>
      </div>
      <div className={s.navScroll}>
        {found ? (
          <div className={s.results} aria-label="Search results" role="region">
            <div className={s.navHeading}>{found.parts.length} part{found.parts.length === 1 ? '' : 's'} · {found.items.length} item{found.items.length === 1 ? '' : 's'}</div>
            <ul>{found.parts.map((p) => row(p, numbers[p.key] ?? sectionNo(p.key), t))}</ul>
            <ul>
              {found.items.slice(0, 40).map((e) => (
                <li key={e.item.label}><button type="button" data-nav className={s.resRow} onClick={() => open(e.item.label)} aria-label={`Open item ${e.item.label}`}>
                  <b>{e.item.label}</b><span>{short(e.item.text, 80)}</span><small>{e.place === 'parts' ? placeTitle(e.main) : statusOf(e)}</small></button></li>
              ))}
            </ul>
            {found.items.length > 40 && <p className={s.muted}>and {found.items.length - 40} more: use a longer word.</p>}
            {!found.parts.length && !found.items.length && <p className={s.muted}>Nothing found for "{q}".</p>}
          </div>
        ) : (
          <>
            {live.status === 'running' && (
              <ul className={s.inbox}>
                <li className={s.draftEntry} data-state="running">
                  <button type="button" data-nav className={s.navRow} aria-current={on('drafting') ? 'true' : undefined} aria-label={`Drafting now. ${nowText(live)}`} onClick={() => setView({ t: 'drafting' })}>
                    <Spin /><span className={s.navTitle}><b>Drafting now</b><em>{nowText(live)}</em></span>
                  </button>
                </li>
              </ul>
            )}
            {live.status === 'done' && !live.dismissed && (
              <ul className={s.inbox}>
                <li className={s.draftEntry} data-state="done">
                  <button type="button" data-nav className={s.navRow} aria-current={on('drafting') ? 'true' : undefined} aria-label={madeLine(live)} onClick={() => setView({ t: 'drafting' })}>
                    <span className={s.tick} aria-hidden>✓</span><span className={s.navTitle}><em>{madeLine(live)}</em></span>
                  </button>
                  <button type="button" className={s.close} aria-label="Dismiss" onClick={replay.dismiss}>✕</button>
                </li>
              </ul>
            )}
            <ul className={s.inbox}>
              <li><Row on={on('needs')} onClick={() => setView({ t: 'needs' })} label={`Needs you, ${needsTotal}`} n={needsTotal || undefined}><span className={s.navTitle}><b>Needs you</b></span></Row></li>
              <li><Row on={on('summary')} onClick={() => setView({ t: 'summary' })} label="Summary"><span className={s.navTitle}><b>Summary</b><em>where every item went</em></span></Row></li>
              <li><Row on={on('instr')} onClick={() => setView({ t: 'instr' })} label={`Your instructions, ${nLive}`} n={nLive}><span className={s.navTitle}><b>Your instructions</b></span></Row></li>
            </ul>
            <div className={s.navHeading}>The response</div>
            <ol className={s.parts}>{SECTIONS.map((p) => row(p, numbers[p.key] ?? sectionNo(p.key)))}</ol>
            {FORMS.length > 0 && <><div className={s.navHeading}>Forms to return</div><ul className={s.parts}>{FORMS.map((p) => row(p, 0))}</ul></>}
            {ATTACH.length > 0 && <><div className={s.navHeading}>Attachments</div><ul className={s.parts}>{ATTACH.map((p) => row(p, 0))}</ul></>}
          </>
        )}
      </div>
      <div className={s.navFoot}>
        <Row on={on('whole')} onClick={() => setView({ t: 'whole' })} label="Whole response" n={n(page.whole) + n(page.whole_criteria)}><span className={s.navTitle}>Whole response</span></Row>
        <Row on={on('sending')} onClick={() => setView({ t: 'sending' })} label="Packaging and sending" n={n(page.sending)}><span className={s.navTitle}>Packaging and sending</span></Row>
        <Row on={on('left')} onClick={() => setView({ t: 'left' })} label="Left out and not criteria" n={lefts}><span className={s.navTitle}>Left out &amp; not criteria</span></Row>
      </div>
    </nav>
  );
}
