// The run screen: what the turn that makes or changes the outline is doing, drawn as pictures. The steps as a track, a ring of items
// placed, a tile per part, the checks as four lanes, and at the end the numbers and the way to answer what is left; then the reply as it
// arrives. What it shows is worked out in lib/outlineRun.ts from the live state.
import { ChatMarkdown } from '../chat/Markdown';
import { progressHead } from '../chat/Working';
import { currentLine, type Pending } from '../lib/chatStream';
import { resultOf, ringOf, runEnded, stepTrack, touchedKeys } from '../lib/outlineRun';
import { InlineError } from '../ui/InlineError';
import { useO } from './ctx';
import page from './outline.module.css';
import { PartsGrid } from './RunParts';
import { CheckLanes } from './RunChecks';
import { PlacedRing, StepTrack } from './RunTrack';
import styles from './runview.module.css';
import type { Run } from './useLiveOutline';

/** A view's title: what the latest tool to speak does ("Making the outline"), else `fallback`. */
export function titleOf(p: Pending, fallback: string): string {
  const latest = p.progress[p.progress.length - 1];
  return (latest && progressHead(latest.name)) ?? fallback;
}

/** The ending: the numbers of what was made, and the way to answer what is left for the user. */
function Banner({ run, touched }: { run: Run; touched: Set<string> | null }) {
  const { o, go } = useO();
  const r = resultOf(o.parts, o.counts.items, run.findings, touched, run.facts.full);
  return (
    <section className={styles.banner} aria-label="Result">
      <ul>{r.nums.map((x) => <li key={x.word} data-you={x.you && x.n > 0 ? true : undefined}><b>{x.n}</b><span>{x.word}</span></li>)}</ul>
      {r.forYou > 0 && <button type="button" className={styles.answer} onClick={() => go({ t: 'needs' })}>Answer in Needs you</button>}
    </section>
  );
}

/** The ring of items placed while a full make goes, the ending once it is over. */
function Summary({ run, ended, touched }: { run: Run; ended: boolean; touched: Set<string> | null }) {
  if (ended) return <Banner run={run} touched={touched} />;
  return run.facts.full ? <PlacedRing ring={ringOf(run.placed, run.total)} counts={run.draft?.counts} /> : null;
}

/** What the run draws under its title: the track, the ring or the ending, the parts and the checks. */
function Body({ run }: { run: Run }) {
  const { o } = useO();
  const running = currentLine(run.pending) !== null;
  const full = run.facts.full;
  const touched = touchedKeys(o.parts, run.draft?.written ?? {}, full);
  // A full make shows no parts until the run names them, so the stored outline's parts do not pass for this run's.
  const parts = full && !run.draft?.parts.length ? [] : o.parts;
  return (
    <>
      <StepTrack track={stepTrack(run.progress, running, o.id === '')} />
      <Summary run={run} ended={runEnded(run.progress, running)} touched={touched} />
      <h3 className={styles.h3}>Parts</h3>
      <PartsGrid parts={parts} touched={touched} />
      {full && <><h3 className={styles.h3}>Checks</h3><CheckLanes findings={run.findings} /></>}
    </>
  );
}

/** The view of a running turn. */
export function DraftingView({ run, bid, title }: { run: Run; bid: string; title: string }) {
  const p = run.pending;
  return (
    <section aria-label={title}>
      <h2 className={page.viewTitle}>{title}</h2>
      <Body run={run} />
      {p.text.trim() && <div className={styles.reply}><ChatMarkdown bid={bid} text={p.text} streaming /></div>}
      {p.error && <InlineError title="The assistant could not answer" error={p.error} />}
    </section>
  );
}
