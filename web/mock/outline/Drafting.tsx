import { useState, type ReactNode } from 'react';
import { Spark } from '../assistant/ai';
import { useO } from './ctx';
import { ITEM_TOTAL, cleanTitle, page, partByKey } from './data';
import { BEAT_NAME, fixedCount, forYouCount, lastBeat, liveCounts, nowBeat, plain, type Beat, type Finding, type LiveState, type Stage } from './replay';
import s from './outline.module.css';

export const Spin = () => <i className={s.spin} aria-hidden />;

/** The outline is cleared and nothing has arrived yet. */
export function EmptyState() {
  const { replay } = useO();
  return (
    <div className={s.emptyBox} role="status">
      <h2>No outline yet</h2>
      <p>The assistant reads the requirements, finds the parts of the response and places every item. You watch it fill in.</p>
      <button type="button" className={s.yes} onClick={replay.start}>Make the outline</button>
    </div>
  );
}

/** A beat's words with the part titles as links that open the part, and the "Answer in Needs you" link. */
export function Say({ text }: { text: string }) {
  const { goPlace, setView } = useO();
  const out: ReactNode[] = [];
  const re = /\[\[(\w+)(?:\|([^\]]+))?\]\]|\{\{needs\|([^}]+)\}\}/g;
  let at = 0, m: RegExpExecArray | null, n = 0;
  while ((m = re.exec(text))) {
    if (m.index > at) out.push(text.slice(at, m.index));
    if (m[3]) out.push(<button key={n++} type="button" className={s.textLink} onClick={() => setView({ t: 'needs' })}>{m[3]}</button>);
    else { const k = m[1]; out.push(<button key={n++} type="button" className={s.textLink} aria-label={`Open ${plain(m[0])}`} onClick={() => goPlace(k)}>{m[2] ?? cleanTitle(partByKey(k)?.title ?? k)}</button>); }
    at = m.index + m[0].length;
  }
  if (at < text.length) out.push(text.slice(at));
  return <>{out}</>;
}

const BEAT_TONE: Record<Stage, string> = { found: 'chipWarn', fixing: 'chipOpen', fixed: 'chipFixed', asking: 'chipYou' };
export function BeatChip({ b, live }: { b: Beat; live: boolean }) {
  return <span className={`${s.fchipState} ${s[BEAT_TONE[b.stage]]}`} data-stage={b.stage}>{live && <Spin />}{b.stage === 'fixed' && <span aria-hidden>✓</span>}{BEAT_NAME[b.stage]}</span>;
}

/** A fix in the Checks list: one line with the latest beat; open it for all the beats. */
function FindingRow({ f }: { f: Finding }) {
  const [open, setOpen] = useState(false);
  const b = lastBeat(f);
  const working = f.state === 'open';
  return (
    <li className={s.finding} data-state={f.state} data-stage={b.stage}>
      <button type="button" className={s.findLine} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the steps of this fix: ${plain(b.text)}`} onClick={() => setOpen(!open)}>
        <BeatChip b={b} live={working} />
        <span className={open ? undefined : s.clamp}>{plain(b.text)}</span>
        <span className={s.caret} data-open={open} aria-hidden>▸</span>
      </button>
      {open && (
        <ol className={s.beats} aria-label="What happened">
          {f.beats.map((x, i) => (
            <li key={x.stage} data-stage={x.stage}><BeatChip b={x} live={working && i === f.beats.length - 1} /><span><Say text={x.text} /></span></li>
          ))}
        </ol>
      )}
    </li>
  );
}

/** The current line of "Drafting now": the latest beat of the fix that is going on. */
function NowLine({ live }: { live: LiveState }) {
  const cur = nowBeat(live);
  if (!cur) return null;
  const working = cur.f.state === 'open';
  return (
    <p className={s.nowLine} data-stage={cur.b.stage} role="status"><BeatChip b={cur.b} live={working} /><span><Say text={cur.b.text} /></span></p>
  );
}

/** After the run: what was fixed, with the reason and the result, and what is left for the user. */
function Record({ live }: { live: LiveState }) {
  const fixed = live.findings.filter((f) => f.state === 'fixed');
  const left = live.findings.filter((f) => f.state === 'left' || f.state === 'question');
  const beat = (f: Finding, stage: Stage) => f.beats.find((b) => b.stage === stage)?.text ?? '';
  return (
    <>
      <section className={s.qGroup} aria-label="What I fixed">
        <h3>What I fixed<span>{fixed.length}</span></h3>
        {fixed.length === 0 ? <p className={s.muted}>Nothing needed fixing.</p> : (
          <ul className={s.recList}>
            {fixed.map((f) => (
              <li key={f.id}>
                <p><span className={s.recLab}>What was wrong</span><Say text={beat(f, 'found')} /></p>
                <p><span className={s.recLab}>What I did</span><Say text={beat(f, 'fixed')} /></p>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className={s.qGroup} aria-label="What I left for you">
        <h3>What I left for you<span>{left.length}</span></h3>
        {left.length === 0 ? <p className={s.muted}>Nothing to answer.</p> : (
          <ul className={s.recList}>
            {left.map((f) => (
              <li key={f.id}>
                <p><span className={s.recLab}>What I saw</span><Say text={beat(f, 'found')} /></p>
                <p><span className={s.recLab}>What I did</span><Say text={beat(f, 'asking')} /></p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function Progress({ live }: { live: LiveState }) {
  const c = liveCounts(live);
  const items = c.parts + c.whole + c.sending + c.left + c.none;
  const total = ITEM_TOTAL;
  const done = items;
  if (live.mode === 'partial') return null;
  return (
    <div className={s.prog} aria-label="Items placed">
      <div className={s.progBar}><i style={{ width: `${Math.round((done / total) * 100)}%` }} /></div>
      <span>{done} of {total} items placed</span>
    </div>
  );
}

/** The drafting, as the real page shows it: the numbered steps with their lines, and the checks. */
export function Drafting() {
  const { live } = useO();
  const run = live.status === 'running';
  const last = live.steps[live.steps.length - 1];
  const ahead = last ? Array.from({ length: Math.max(0, last.n - last.k) }, (_, i) => last.k + i + 1) : [];
  const n = last?.n ?? 5;
  return (
    <div aria-label="Drafting now">
      <h2 className={s.viewTitle}>{run ? 'Drafting the outline' : live.mode === 'partial' ? 'The outline was changed' : 'The outline was made'}</h2>
      <p className={s.viewSub}>{run ? 'The outline fills in where it will finally sit. Open any part on the left: a ready one reads normally.' : live.mode === 'partial' ? `${page.parts.length} parts, ${page.counts.items} items.` : `${page.parts.length} parts, ${page.counts.items} items. I fixed ${fixedCount(live)} ${fixedCount(live) === 1 ? 'thing' : 'things'} on the way and left ${forYouCount(live)} for you.`}</p>
      <Progress live={live} />
      {run && <NowLine live={live} />}
      <ol className={s.steps} aria-label="Steps">
        {live.steps.map((st, i) => {
          const cur = run && i === live.steps.length - 1;
          return (
            <li key={st.k} data-state={cur ? 'current' : 'done'}>
              <div className={s.stepHead}>{cur ? <Spin /> : <span className={s.tick} aria-hidden>✓</span>}<b>Step {st.k} of {st.n}</b><span>{st.name}</span></div>
              {st.lines.length > 0 && <ul className={s.stepLines}>{st.lines.map((l, k) => <li key={k}><span className={s.clamp}>{l}</span></li>)}</ul>}
            </li>
          );
        })}
        {run && ahead.map((k) => <li key={k} data-state="ahead"><div className={s.stepHead}><span className={s.dot} aria-hidden /><b>Step {k} of {n}</b></div></li>)}
      </ol>
      {live.mode === 'full' && (run || live.findings.length === 0 ? (
        <section className={s.qGroup} aria-label="Checks">
          <h3>Checks<span>{live.findings.length}</span></h3>
          {live.findings.length === 0 ? <p className={s.muted}>{run ? 'I check the order of the parts and where each item sits once they are known.' : 'No checks.'}</p> : <ul>{live.findings.map((f) => <FindingRow key={f.id} f={f} />)}</ul>}
        </section>
      ) : <Record live={live} />)}
      {live.reply && (
        <section className={s.reply} aria-label="The assistant says"><Spark size={14} /><p>{live.reply}</p></section>
      )}
    </div>
  );
}
