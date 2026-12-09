// What the run screen draws, worked out from the live state: the step track, the ring and the read counts, a tile per part, the lane
// each check is in, and the numbers at the end. Pure; the components only draw what these return.
import type { BuildCounts, BuildFinding } from './outlineBuild';
import { lastBeat } from './outlineBuild';
import type { LivePart, PartState } from './outlineLive';
import { runFacts } from './outlineLive';
import type { OutlineProgress } from './outlineProgress';
import { subCounts } from './outlineSubs';

export type StepState = 'done' | 'current' | 'ahead';
export interface TrackStep { name: string; state: StepState; /** One short line, on the current step only. */ line: string }
export interface Track { full: boolean; steps: TrackStep[] }

/** The steps of a full make, in the order the tool does them (the tool checks before it writes the plans). */
export const FULL_STEPS = ['Read', 'Find parts', 'Place items', 'Check', 'Plan'];
/** The two steps of a change in words. */
export const CHANGE_STEPS = ['Place again', 'Plan'];

const FULL_AT: Record<string, number> = { read: 0, find: 1, place: 2, check: 3, write: 4, finish: 4 };

/** Whether the outline tool has said something and is not saying anything now: its work is over (the reply may still arrive). */
export const runEnded = (p: OutlineProgress, running: boolean): boolean => !running && (p.steps.length > 0 || p.before.lines.length > 0);

/** The index of the step a run is in: past the last once it has ended. */
function stepAt(p: OutlineProgress, running: boolean, full: boolean, count: number): number {
  if (runEnded(p, running)) return count;
  if (!full) return p.before.lines.some((l) => /^(Writing|Putting)/.test(l)) ? 1 : 0;
  const last = p.steps[p.steps.length - 1];
  return last ? (FULL_AT[runFacts(p).phase] ?? Math.min(last.k - 1, count - 1)) : 0;
}

/** The step track from the tool's lines. `running` is whether the tool still works; `fresh` is a run with no stored outline, which can
 *  only be a full make, so its track is the full one before the tool has said anything. A change in words has no numbered steps: it is
 *  in "Plan" once it says it is writing, else in "Place again". */
export function stepTrack(p: OutlineProgress, running: boolean, fresh: boolean): Track {
  const full = p.steps.length > 0 || (fresh && p.before.lines.length === 0);
  const names = full ? FULL_STEPS : CHANGE_STEPS;
  const last = p.steps[p.steps.length - 1];
  const lines = last ? last.lines : p.before.lines;
  const said = lines[lines.length - 1] ?? last?.name ?? 'Starting';
  const at = stepAt(p, running, full, names.length);
  return { full, steps: names.map((name, i) => ({ name, state: i < at ? 'done' : i === at ? 'current' : 'ahead', line: i === at ? said : '' })) };
}

export interface Ring { done: number; total: number; pct: number }

/** Items placed out of all items; the ring is empty until the total is known. */
export function ringOf(placed: number, total: number): Ring {
  const done = total > 0 ? Math.min(placed, total) : placed;
  return { done, total, pct: total > 0 ? Math.round((done / total) * 100) : 0 };
}

/** What was read, as the ring's side numbers; none until the reading is done. */
export function readStats(c: BuildCounts | null | undefined): { name: string; n: number }[] {
  return c ? [{ name: 'requirements', n: c.requirements }, { name: 'gates', n: c.gates }, { name: 'criteria', n: c.criteria }, { name: 'rules', n: c.rules }] : [];
}

export interface Tile { key: string; state: PartState; items: number; pct: number; subs: number; dim: boolean }

/** The keys of the parts a change in words makes again (a part being placed or written, or already written), or null when every
 *  part counts: a full make, or a change that has not named its parts yet. */
export function touchedKeys(parts: Pick<LivePart, 'key' | 'state'>[], written: Record<string, unknown>, full: boolean): Set<string> | null {
  if (full) return null;
  const keys = parts.filter((p) => p.state !== 'ready' || written[p.key] !== undefined).map((p) => p.key);
  return keys.length > 0 ? new Set(keys) : null;
}

/** A tile per part, in order. The bar is how full the part is next to the fullest part, and full once it is ready. */
export function tilesOf(parts: LivePart[], touched: Set<string> | null): Tile[] {
  const most = Math.max(1, ...parts.map((p) => p.items.length));
  const subs = subCounts(parts);
  return parts.map((p) => {
    const items = p.items.length;
    const pct = p.state === 'ready' ? 100 : p.state === 'waiting' ? 0 : Math.min(100, Math.round((items / most) * 100));
    return { key: p.key, state: p.state, items, pct, subs: subs[p.key] ?? 0, dim: touched !== null && !touched.has(p.key) };
  });
}

export type Lane = 'found' | 'fixing' | 'fixed' | 'you';
export const LANES: { id: Lane; name: string }[] = [{ id: 'found', name: 'Found' }, { id: 'fixing', name: 'Fixing' }, { id: 'fixed', name: 'Fixed' }, { id: 'you', name: 'For you' }];

/** The lane a check is in: for you when it asks or could not be settled, fixed once fixed, else fixing or found by its latest beat. */
export function laneOf(f: BuildFinding): Lane {
  if (f.state === 'question' || f.state === 'left' || f.state === 'not_settled') return 'you';
  if (f.state === 'fixed') return 'fixed';
  return lastBeat(f).stage === 'fixing' ? 'fixing' : 'found';
}

/** The checks in each lane, each in the order they were found. */
export function lanesOf(findings: BuildFinding[]): Record<Lane, BuildFinding[]> {
  const out: Record<Lane, BuildFinding[]> = { found: [], fixing: [], fixed: [], you: [] };
  for (const f of findings) out[laneOf(f)].push(f);
  return out;
}

export interface Result { nums: { word: string; n: number; you?: boolean }[]; forYou: number }

/** The numbers at the end of a run: parts, items, sub-sections, fixed and for you; for a change in words, the parts made again and not. */
export function resultOf(parts: LivePart[], items: number, findings: BuildFinding[], touched: Set<string> | null, full: boolean): Result {
  const lanes = lanesOf(findings);
  const forYou = lanes.you.length;
  if (!full) {
    const again = touched?.size ?? 0;
    return { nums: [{ word: 'parts made again', n: again }, { word: 'parts unchanged', n: parts.length - again }], forYou };
  }
  const subs = Object.values(subCounts(parts)).reduce((a, b) => a + b, 0);
  return { nums: [{ word: 'parts', n: parts.length }, { word: 'items', n: items }, { word: 'sub-sections', n: subs }, { word: 'fixed', n: lanes.fixed.length }, { word: 'for you', n: forYou, you: true }], forYou };
}
