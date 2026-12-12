// The strip above the Plan table while the outline is made: the steps with the done ones ticked and the current one bold, one line on what
// is happening with the real counts the build events give, and how far the bar is. Pure. A total that is not known yet is never made up:
// the line says only what is known and the bar has no length.
import { beatLine, lastBeat, type BuildCounts, type BuildFinding, type OutlineDraft } from './outlineBuild';
import type { Phase } from './outlineLive';

export type StepState = 'done' | 'current' | 'ahead';
export interface StripStep { name: string; state: StepState }
/** `pct` is null when the run does not know how far it is (the bar then only moves). */
export interface Strip { steps: StripStep[]; line: string; pct: number | null }

/** The steps of a full make, as the page names them. */
export const FULL_STEPS = ['Reading what the buyer prescribes', "Finding the buyer's sections", 'Placing every item', 'Checking and fixing'];
/** The two steps of a change in words. */
export const CHANGE_STEPS = ['Placing again', 'Putting together'];

const AT: Record<Phase, number> = { '': 0, read: 0, find: 1, place: 2, check: 3, finish: 4 };

/** What the strip is drawn from: a full make's step, or a change in words' step (`changeAt`), the build so far, and the latest line the
 *  tool said (for a run with no known step). */
export interface StripIn { full: boolean; phase: Phase; changeAt: 0 | 1; draft: OutlineDraft | null; said: string; current: BuildFinding | undefined; asking: number }

/** How many items the buyer asks for, once the documents are read. */
export const totalOf = (c: BuildCounts | null | undefined): number => (c ? c.requirements + c.gates + c.criteria + c.rules : 0);

const pctOf = (n: number, total: number): number | null => (total > 0 ? Math.min(100, Math.round((n / total) * 100)) : null);

const steps = (names: string[], at: number): StripStep[] => names.map((name, i) => ({ name, state: i < at ? 'done' : i === at ? 'current' : 'ahead' }));

function readLine(d: OutlineDraft | null): string {
  const n = totalOf(d?.counts);
  return `Reading the response format, page limits, forms to return and the scoring.${n > 0 ? ` ${n} requirements and criteria found so far.` : ''}`;
}

function findLine(d: OutlineDraft | null): { line: string; pct: number | null } {
  const so = d?.parts.filter((p) => !p.added).length ?? 0;
  const of = d?.prescribed?.length ?? 0;
  const head = so === 0 ? "Finding the buyer's sections." : of >= so ? `${so} of ${of} so far.` : `${so} so far.`;
  return { line: `${head} A section can get its owner, reviewer, pages and date as soon as it appears.`, pct: of >= so ? pctOf(so, of) : null };
}

function placeLine(d: OutlineDraft | null): { line: string; pct: number | null } {
  const placed = d?.items.length ?? 0;
  const total = totalOf(d?.counts);
  const head = total > 0 ? `${Math.min(placed, total)} of ${total} placed.` : `${placed} placed so far.`;
  return { line: `${head} Counts and "scored by" grow as items land.`, pct: pctOf(placed, total) };
}

const CHECK = 'Every requirement in exactly one place, every criterion placed. A fix shows as a move; a choice only you can make goes to "Needs you".';

const PHASE_LINE: Record<Phase, (i: StripIn) => { line: string; pct: number | null }> = {
  '': (i) => ({ line: i.said || 'Starting', pct: null }),
  read: (i) => ({ line: readLine(i.draft), pct: null }),
  find: (i) => findLine(i.draft),
  place: (i) => placeLine(i.draft),
  check: (i) => ({ line: `${i.current ? beatLine(lastBeat(i.current)) : CHECK}${i.asking > 0 ? ` ${i.asking} for you in "Needs you".` : ''}`, pct: null }),
  finish: () => ({ line: 'Putting the outline together.', pct: 100 }),
};

/** The strip: steps, the line, and the bar. */
export function stripOf(i: StripIn): Strip {
  if (!i.full) return { steps: steps(CHANGE_STEPS, i.changeAt), line: i.said || 'Starting', pct: null };
  return { steps: steps(FULL_STEPS, AT[i.phase]), ...PHASE_LINE[i.phase](i) };
}
