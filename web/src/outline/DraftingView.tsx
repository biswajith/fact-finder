// "Drafting now": what the running turn is doing, told in order. The plan and tools of the turn as small lines, the progress of the items
// placed, the outline tool's numbered steps with what each found, the current fix, the checks (each fix told from what was found to what
// was done, or asked), and the reply as it arrives. The parts themselves are in the nav, filling in; this view tells how.
import { useState } from 'react';
import { ChatMarkdown } from '../chat/Markdown';
import { Steps, Tools } from '../chat/PlanViews';
import { Busy, progressHead } from '../chat/Working';
import { currentLine, type Pending } from '../lib/chatStream';
import { beatLine, countsLine, lastBeat, type BuildFinding, type Stage } from '../lib/outlineBuild';
import { type LineGroup } from '../lib/outlineProgress';
import { busyLabel, planOf } from '../lib/planView';
import { InlineError } from '../ui/InlineError';
import { BeatChip, Say, Spin } from './Beats';
import { useO } from './ctx';
import styles from './drafting.module.css';
import page from './outline.module.css';
import type { Run } from './useLiveOutline';

/** A view's title: what the latest tool to speak does ("Making the outline"), else `fallback`. */
export function titleOf(p: Pending, fallback: string): string {
  const latest = p.progress[p.progress.length - 1];
  return (latest && progressHead(latest.name)) ?? fallback;
}

/** What a step (or the lines before any step) found. */
const Found = ({ g }: { g: LineGroup }) => (g.lines.length > 0 ? <ul className={styles.stepLines} aria-label="What it found">{g.lines.map((l, i) => <li key={i}>{l}</li>)}</ul> : null);

/** The outline tool's numbered steps with what each found, or its plain lines when it says no steps. */
function ProgressSteps({ run }: { run: Run }) {
  const { progress: p } = run;
  const now = currentLine(run.pending) !== null;
  if (!p.steps.length) {
    if (!p.before.lines.length) return null;
    return (
      <ul className={styles.plainLines} aria-label="Progress">
        {p.before.lines.map((l, i) => {
          const going = now && i === p.before.lines.length - 1;
          return <li key={i} data-done={!going || undefined}>{going ? <Spin /> : <span className={styles.tick} aria-hidden="true" />}{l}</li>;
        })}
      </ul>
    );
  }
  return (
    <>
      <Found g={p.before} />
      <ol className={styles.steps} aria-label="Steps">
        {p.steps.map((s) => (
          <li key={s.k} aria-label={`Step ${s.k} of ${s.n}: ${s.name}`} aria-current={s.state === 'current' ? 'step' : undefined} data-state={s.state}>
            <div className={styles.stepHead}>{s.state === 'current' ? <Spin /> : <span className={styles.tick} aria-hidden="true" />}<b>Step {s.k} of {s.n}</b><span>{s.name}</span></div>
            <Found g={s} />
          </li>
        ))}
        {p.ahead.map((a) => <li key={a.k} data-state="ahead" aria-label={`Step ${a.k} of ${a.n} (not reached yet)`}><div className={styles.stepHead}><span className={styles.dot} aria-hidden="true" /><b>Step {a.k} of {a.n}</b></div></li>)}
      </ol>
    </>
  );
}

/** How many items are placed of the ones the buyer asks for. */
function Placed({ run }: { run: Run }) {
  if (!run.facts.full || run.total <= 0) return null;
  const done = Math.min(run.placed, run.total);
  return (
    <div className={styles.prog}>
      <div className={styles.progBar} role="progressbar" aria-label="Items placed" aria-valuemin={0} aria-valuemax={run.total} aria-valuenow={done}><i ref={(el) => el?.style.setProperty('--pct', `${Math.round((done / run.total) * 100)}%`)} /></div>
      <span>{done} of {run.total} items placed</span>
    </div>
  );
}

/** On a beat that asks the user, a link to Needs you. */
export function AnswerLink({ stage }: { stage: Stage }) {
  const { go } = useO();
  if (stage !== 'asking') return null;
  return <button type="button" className={`${styles.textLink} ${styles.answerBtn}`} onClick={() => go({ t: 'needs' })}>Answer in Needs you</button>;
}

/** The latest beat of the fix that is going on, or else the line the tool is saying now. */
function Now({ run }: { run: Run }) {
  const line = currentLine(run.pending);
  const f = run.current;
  if (f) {
    const b = lastBeat(f);
    return <p className={styles.now} data-stage={b.stage} role="status" aria-label="Now"><BeatChip stage={b.stage} live /><span><Say text={beatLine(b)} /></span></p>;
  }
  return line ? <p className={styles.now} role="status" aria-label="Now"><Spin /><span>{line.text}</span></p> : <p className={styles.now} role="status" aria-label="Now">Waiting for the next step</p>;
}

/** A fix as one line with its latest beat; open it for every beat. */
function FindingRow({ f }: { f: BuildFinding }) {
  const [open, setOpen] = useState(false);
  const b = lastBeat(f);
  const going = f.state === 'open';
  return (
    <li className={styles.finding} data-state={f.state} data-stage={b.stage}>
      <button type="button" className={styles.findLine} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the steps of this fix: ${f.text}`} onClick={() => setOpen(!open)}>
        <BeatChip stage={b.stage} live={going} />
        <span className={open ? undefined : styles.clamp}>{beatLine(b)}</span>
        <span className={styles.caret} data-open={open} aria-hidden="true">▸</span>
      </button>
      {!open && <AnswerLink stage={b.stage} />}
      {open && (
        <ol className={styles.beats} aria-label="What happened">
          {f.beats.map((x, i) => (
            <li key={i} data-stage={x.stage}><BeatChip stage={x.stage} live={going && i === f.beats.length - 1} /><span><Say text={beatLine(x)} /><AnswerLink stage={x.stage} /></span></li>
          ))}
        </ol>
      )}
    </li>
  );
}

function Checks({ run }: { run: Run }) {
  return (
    <section className={styles.sect} aria-label="Checks">
      <h3>Checks<span>{run.findings.length}</span></h3>
      {run.findings.length === 0
        ? <p className={styles.muted}>I check the order of the parts and where each item sits once they are known.</p>
        : <ul>{run.findings.map((f) => <FindingRow key={f.id} f={f} />)}</ul>}
    </section>
  );
}

/** The view of a running turn: its plan and tools, how far it has got, the steps, the current fix, the checks, and the reply. */
export function DraftingView({ run, bid, title }: { run: Run; bid: string; title: string }) {
  const p = run.pending;
  const plan = planOf(p.text, p.planning);
  const words = plan ? plan.body : p.text;
  const counts = run.draft?.counts;
  return (
    <section aria-label={title}>
      <h2 className={page.viewTitle}>{title}</h2>
      <p className={page.viewSub}>{run.facts.full ? 'The outline fills in on the left, part by part. Open a part that is ready and read it while the rest is drafted.' : 'The parts the change touches are drafted again; the others stay as they are.'}</p>
      <Busy label={busyLabel(p.text, p.planning, p.tools)} />
      {plan && <Steps bid={bid} plan={plan} />}
      <Tools tools={p.tools} />
      {counts && <p className={styles.muted} aria-label="What the buyer asks for">{countsLine(counts)}</p>}
      <Placed run={run} />
      <Now run={run} />
      <ProgressSteps run={run} />
      <Checks run={run} />
      {words.trim() && <div className={styles.reply}><ChatMarkdown bid={bid} text={words} streaming /></div>}
      {p.error && <InlineError title="The assistant could not answer" error={p.error} />}
    </section>
  );
}
