import { useState } from 'react';
import { Spark } from '../assistant/ai';
import { useO } from './ctx';
import { Say, Spin } from './Drafting';
import { ITEM_TOTAL, cleanTitle, page, partByKey, splitOf } from './data';
import { splitFor } from './subs';
import { BEAT_NAME, fixedCount, forYouCount, lastBeat, liveCountOf, liveCounts, nowBeat, partPhase, plain, type Finding, type LiveState, type PartPhase } from './replay';
import o from './outline.module.css';
import v from './VisualDrafting.module.css';

const FULL_STAGES = ['Read', 'Find parts', 'Place items', 'Plan', 'Check'];
const PARTIAL_STAGES = ['Place again', 'Plan'];
const PHASE_WORD: Record<PartPhase, string> = { waiting: 'waiting', placing: 'placing items', placed: 'items placed', writing: 'writing the plan', ready: 'ready' };

/** The stages as a row: done ticked, current pulsing, ahead grey, and one line under the current one. */
function StageTrack({ live }: { live: LiveState }) {
  const run = live.status === 'running';
  const names = live.mode === 'partial' ? PARTIAL_STAGES : FULL_STAGES;
  const last = live.steps[live.steps.length - 1];
  const cur = run ? (last?.k ?? 1) : names.length + 1;
  const line = last ? (last.lines[last.lines.length - 1] ?? last.name) : 'Starting';
  return (
    <ol className={v.track} aria-label="Stages">
      {names.map((name, i) => {
        const k = i + 1;
        const state = k < cur ? 'done' : k === cur ? 'current' : 'ahead';
        return (
          <li key={name} className={v.stage} data-state={state} aria-current={state === 'current' ? 'step' : undefined}>
            <span className={v.node} aria-hidden>{state === 'done' ? '✓' : state === 'current' ? <Spin /> : k}</span>
            <b>{name}</b>
            <span className={v.sr}>{state === 'done' ? ', done' : state === 'current' ? ', now' : ', next'}</span>
            {state === 'current' && <span className={`${v.stageLine} ${o.clamp}`}>{line}</span>}
          </li>
        );
      })}
    </ol>
  );
}

/** The big number: items placed out of the total, as a ring, with what was read beside it. */
function Headline({ live }: { live: LiveState }) {
  const c = liveCounts(live);
  const done = c.parts + c.whole + c.sending + c.left + c.none;
  const R = 52, C = 2 * Math.PI * R;
  const stats: [string, number][] = live.read ? [['requirements', live.read.requirements], ['gates', live.read.gates], ['criteria', live.read.criteria], ['rules', live.read.rules]] : [];
  return (
    <div className={v.head}>
      <div className={v.ringWrap} role="progressbar" aria-label="Items placed" aria-valuenow={done} aria-valuemin={0} aria-valuemax={ITEM_TOTAL} aria-valuetext={`${done} of ${ITEM_TOTAL} items placed`}>
        <svg viewBox="0 0 120 120" className={v.ring} aria-hidden>
          <circle cx="60" cy="60" r={R} className={v.ringBg} />
          <circle cx="60" cy="60" r={R} className={v.ringFg} strokeDasharray={C} strokeDashoffset={C * (1 - Math.min(1, done / ITEM_TOTAL))} transform="rotate(-90 60 60)" />
        </svg>
        <div className={v.ringText}><b>{done}</b><span>of {ITEM_TOTAL} items placed</span></div>
      </div>
      {stats.length > 0 && (
        <ul className={v.stats} aria-label="What I read">
          {stats.map(([name, n]) => <li key={name}><b>{n}</b><span>{name}</span></li>)}
        </ul>
      )}
    </div>
  );
}

/** One part as a tile: its number and title, how full it is, and what it is doing. */
function Tile({ k, no, live }: { k: string; no: number | null; live: LiveState }) {
  const { goPlace, liveOn } = useO();
  const p = partByKey(k);
  // Sub-sections show once the part's plan has arrived (while the run is on) and stay after it.
  const sp = p ? splitFor(live, liveOn, p) : null;
  const title = cleanTitle(p?.title ?? k);
  const ph = partPhase(live, k);
  const n = liveCountOf(live, k);
  const target = Math.max(p?.items.length ?? 0, n, 1);
  const touched = live.mode === 'partial' ? live.touched.includes(k) : undefined;
  const flash = live.flash[k];
  return (
    <li className={v.tileLi}>
      <button type="button" className={v.tile} data-phase={ph} data-touched={touched} aria-label={`${no ? `Part ${no}: ` : ''}${title}, ${PHASE_WORD[ph]}, ${n} ${n === 1 ? 'item' : 'items'}${sp ? `, ${sp.subs.length} sub-sections` : ''}`} onClick={() => goPlace(k)}>
        {flash ? <i key={flash} className={v.flash} aria-hidden /> : null}
        <span className={v.tileTop}>
          <span className={v.tileNo}>{no ?? '+'}</span>
          <span className={v.tileState} aria-hidden>{ph === 'writing' ? <Spin /> : ph === 'ready' ? '✓' : ''}</span>
        </span>
        <span className={`${v.tileTitle} ${o.clamp}`}>{title}</span>
        <span className={v.tileBar} aria-hidden><i style={{ width: `${Math.min(100, Math.round((n / target) * 100))}%` }} /></span>
        <span className={v.tileCount}>{n} {n === 1 ? 'item' : 'items'}</span>
        {sp && <span className={v.tileSub}>{sp.subs.length} sub-sections</span>}
      </button>
    </li>
  );
}

/** The outline filling in: one tile per part, in order. */
function PartsGrid({ live }: { live: LiveState }) {
  if (live.rows.length === 0) return <p className={o.muted}>The parts show here once I find them.</p>;
  let no = 0;
  return (
    <ul className={v.grid} aria-label="Parts">
      {live.rows.map((r) => <Tile key={r.key} k={r.key} no={r.kind === 'section' ? ++no : null} live={live} />)}
    </ul>
  );
}

type Col = 'found' | 'fixing' | 'fixed' | 'you';
const COLS: { id: Col; name: string }[] = [{ id: 'found', name: 'Found' }, { id: 'fixing', name: 'Fixing' }, { id: 'fixed', name: 'Fixed' }, { id: 'you', name: 'For you' }];
const colOf = (f: Finding): Col => (f.state === 'left' || f.state === 'question' ? 'you' : f.state === 'fixed' ? 'fixed' : lastBeat(f).stage === 'fixing' ? 'fixing' : 'found');

/** A finding as a small card; picking it shows its steps in the panel under the lane. */
function Card({ f, on, pick }: { f: Finding; on: boolean; pick: () => void }) {
  const b = lastBeat(f);
  return (
    <li className={v.card} data-stage={b.stage} data-on={on || undefined}>
      <button type="button" className={v.cardBtn} aria-expanded={on} aria-controls="check-story" aria-label={`${on ? 'Hide' : 'Show'} the steps of this fix: ${plain(b.text)}`} onClick={pick}>
        <span className={o.clamp}>{f.state === 'open' && <Spin />}{plain(b.text)}</span>
      </button>
    </li>
  );
}

/** The picked finding told in full, across the width of the lane: each step on its own line, the chip beside it. */
function Story({ f, close }: { f: Finding; close: () => void }) {
  const working = f.state === 'open';
  return (
    <section id="check-story" className={v.story} aria-label="What happened">
      <div className={v.storyHead}><b>{plain(f.text)}</b><button type="button" className={v.storyClose} aria-label="Close the steps" onClick={close}>×</button></div>
      <ol>
        {f.beats.map((x, i) => <li key={x.stage} data-stage={x.stage}><span className={v.stepName}>{working && i === f.beats.length - 1 && <Spin />}{BEAT_NAME[x.stage]}</span><span><Say text={x.text} /></span></li>)}
      </ol>
    </section>
  );
}

/** The checks as a lane: a finding moves from Found to Fixing to Fixed, or to For you. */
function Lane({ live }: { live: LiveState }) {
  const [picked, setPicked] = useState<string | null>(null);
  const shown = live.findings.find((f) => f.id === picked);
  return (
    <>
      <section className={v.lane} aria-label="Checks">
        {COLS.map((c) => {
          const fs = live.findings.filter((f) => colOf(f) === c.id);
          return (
            <div key={c.id} className={v.col} data-col={c.id}>
              <h3>{c.name}<span>{fs.length}</span></h3>
              {fs.length === 0 ? <p className={v.none} aria-hidden>–</p> : <ul>{fs.map((f) => <Card key={f.id} f={f} on={f.id === picked} pick={() => setPicked(f.id === picked ? null : f.id)} />)}</ul>}
            </div>
          );
        })}
      </section>
      {shown && <Story f={shown} close={() => setPicked(null)} />}
    </>
  );
}

/** A small live strip under the stages: the latest line of the fix that is going on. */
function Now({ live }: { live: LiveState }) {
  const cur = nowBeat(live);
  if (!cur) return null;
  return <p className={v.now} role="status"><span className={v.stepName}>{cur.f.state === 'open' && <Spin />}{BEAT_NAME[cur.b.stage]}</span><span className={o.clamp}>{plain(cur.b.text)}</span></p>;
}

/** After the run: the result as big numbers, and the way to answer what is left. */
function Result({ live }: { live: LiveState }) {
  const { setView } = useO();
  const fixed = fixedCount(live), you = forYouCount(live);
  const nums: [number, string][] = live.mode === 'partial'
    ? [[live.touched.length, 'parts made again'], [page.parts.length - live.touched.length, 'parts unchanged']]
    : [[page.parts.length, 'parts'], [page.counts.items, 'items'], [page.parts.reduce((n, p) => n + (splitOf(p)?.subs.length ?? 0), 0), 'sub-sections'], [fixed, 'fixed'], [you, 'for you']];
  return (
    <section className={v.result} aria-label="Result">
      <ul>{nums.map(([n, w]) => <li key={w} data-w={w}><b>{n}</b><span>{w}</span></li>)}</ul>
      {you > 0 && <button type="button" className={o.yes} onClick={() => setView({ t: 'needs' })}>Answer in Needs you</button>}
    </section>
  );
}

/** The drafting shown mostly as pictures: the stages, a ring of items placed, a tile per part, and the checks as a lane. */
export function VisualDrafting() {
  const { live } = useO();
  const run = live.status === 'running';
  return (
    <div className={v.root} aria-label="Drafting now">
      <h2 className={o.viewTitle}>{run ? 'Drafting the outline' : live.mode === 'partial' ? 'The outline was changed' : 'The outline was made'}</h2>
      <StageTrack live={live} />
      {run && <Now live={live} />}
      {run && live.mode === 'full' && <Headline live={live} />}
      {!run && <Result live={live} />}
      <h3 className={v.h3}>The parts</h3>
      <PartsGrid live={live} />
      {live.mode === 'full' && (<><h3 className={v.h3}>Checks</h3><Lane live={live} /></>)}
      {live.reply && <section className={o.reply} aria-label="The assistant says"><Spark size={14} /><p>{live.reply}</p></section>}
    </div>
  );
}
