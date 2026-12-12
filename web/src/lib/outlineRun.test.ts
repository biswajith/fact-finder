import { describe, expect, it } from 'vitest';
import type { BuildFinding } from './outlineBuild';
import type { LivePart } from './outlineLive';
import { outlineProgress } from './outlineProgress';
import { laneOf, lanesOf, readStats, resultOf, ringOf, runEnded, stepTrack, tilesOf, touchedKeys } from './outlineRun';

const finding = (id: string, state: BuildFinding['state'], stage: BuildFinding['beats'][number]['stage']): BuildFinding => ({ id, text: `check ${id}`, state, did: [], parts: [], beats: [{ stage, text: `check ${id}` }], at: 0 });
const part = (key: string, state: LivePart['state'], items: number, subs = 0): LivePart => ({
  key, state, items: Array.from({ length: items }, (_, i) => ({ label: `${key}-${i}` })),
  plan: subs ? { split: { subsections: Array.from({ length: subs }, () => ({})) } } : null,
} as unknown as LivePart);

const heads = ['Step 1 of 5: Reading the documents', 'Step 2 of 5: Finding the parts', 'Step 3 of 5: Placing each line', 'Step 4 of 5: Checking the outline', 'Step 5 of 5: Putting the outline together'];

describe('laneOf', () => {
  it('puts an open check in Found, or in Fixing once its latest beat says so', () => {
    expect(laneOf(finding('a', 'open', 'found'))).toBe('found');
    expect(laneOf(finding('a', 'open', 'fixing'))).toBe('fixing');
  });
  it('puts a fixed check in Fixed and one that asks, was left, or could not be settled in For you', () => {
    expect(laneOf(finding('a', 'fixed', 'fixed'))).toBe('fixed');
    for (const s of ['question', 'left', 'not_settled'] as const) expect(laneOf(finding('a', s, 'asking'))).toBe('you');
  });
  it('groups checks by lane in the order found', () => {
    const l = lanesOf([finding('1', 'open', 'found'), finding('2', 'fixed', 'fixed'), finding('3', 'open', 'found'), finding('4', 'question', 'asking')]);
    expect(Object.fromEntries(Object.entries(l).map(([k, v]) => [k, v.map((f) => f.id)]))).toEqual({ found: ['1', '3'], fixing: [], fixed: ['2'], you: ['4'] });
  });
});

describe('stepTrack', () => {
  const state = (t: ReturnType<typeof stepTrack>) => t.steps.map((s) => `${s.name}:${s.state}`);
  it('ticks the steps before the current one, rings the current one with one line under it, and leaves the rest ahead', () => {
    const t = stepTrack(outlineProgress([...heads.slice(0, 3), 'Placing 12 items in 4 parts']), true, false);
    expect(state(t)).toEqual(['Read:done', 'Find parts:done', 'Place items:current', 'Check:ahead', 'Put together:ahead']);
    expect(t.steps.map((s) => s.line)).toEqual(['', '', 'Placing 12 items in 4 parts', '', '']);
  });
  it('shows the step name as the line when the step has said nothing yet, and Put together as the last step while the outline is put together', () => {
    expect(stepTrack(outlineProgress(heads.slice(0, 2)), true, false).steps[1].line).toBe('Finding the parts');
    expect(state(stepTrack(outlineProgress(heads), true, false))).toEqual(['Read:done', 'Find parts:done', 'Place items:done', 'Check:done', 'Put together:current']);
  });
  it('ticks every step once the tool has ended', () => {
    const p = outlineProgress(heads);
    expect(runEnded(p, false)).toBe(true);
    expect(stepTrack(p, false, false).steps.every((s) => s.state === 'done' && s.line === '')).toBe(true);
  });
  it('shows a change in words as its 2 steps, in Put together once it says so', () => {
    const placing = stepTrack(outlineProgress(['Applying the change']), true, false);
    expect(placing.full).toBe(false);
    expect(state(placing)).toEqual(['Place again:current', 'Put together:ahead']);
    expect(state(stepTrack(outlineProgress(['Applying the change', 'Putting the outline together']), true, false))).toEqual(['Place again:done', 'Put together:current']);
  });
  it('is the full track before the tool says anything when there is no stored outline; a run with a stored outline is a change', () => {
    expect(stepTrack(outlineProgress([]), false, true).steps[0]).toEqual({ name: 'Read', state: 'current', line: 'Starting' });
    expect(stepTrack(outlineProgress([]), false, false).full).toBe(false);
    expect(runEnded(outlineProgress([]), false)).toBe(false);
  });
});

describe('ringOf and readStats', () => {
  it('counts items placed out of all items, never past the total', () => {
    expect(ringOf(30, 120)).toEqual({ done: 30, total: 120, pct: 25 });
    expect(ringOf(130, 120)).toEqual({ done: 120, total: 120, pct: 100 });
    expect(ringOf(5, 0)).toEqual({ done: 5, total: 0, pct: 0 });
  });
  it('lists the read counts in order, none before the reading is done', () => {
    expect(readStats({ requirements: 7, gates: 2, criteria: 3, rules: 1 }).map((s) => `${s.n} ${s.name}`)).toEqual(['7 requirements', '2 gates', '3 criteria', '1 rules']);
    expect(readStats(null)).toEqual([]);
  });
});

describe('tilesOf and touchedKeys', () => {
  const parts = [part('A', 'ready', 4, 2), part('B', 'placing', 2), part('C', 'waiting', 0)];
  it('gives each part its items, a bar next to the fullest part (full when ready, empty when waiting) and its sub-sections', () => {
    expect(tilesOf(parts, null).map((t) => [t.key, t.state, t.items, t.pct, t.subs, t.dim])).toEqual([['A', 'ready', 4, 100, 2, false], ['B', 'placing', 2, 50, 0, false], ['C', 'waiting', 0, 0, 0, false]]);
  });
  it('dims the parts a change in words leaves alone, and none when no part is named yet or the run is a full make', () => {
    const t = touchedKeys(parts, {}, false);
    expect([...(t ?? [])]).toEqual(['B', 'C']);
    expect(tilesOf(parts, t).map((x) => x.dim)).toEqual([true, false, false]);
    expect(touchedKeys([part('A', 'ready', 1)], {}, false)).toBeNull();
    expect([...(touchedKeys([part('A', 'ready', 1)], { A: {} }, false) ?? [])]).toEqual(['A']);
    expect(touchedKeys(parts, {}, true)).toBeNull();
  });
});

describe('resultOf', () => {
  const fs = [finding('1', 'fixed', 'fixed'), finding('2', 'fixed', 'fixed'), finding('3', 'question', 'asking')];
  it('counts parts, items, sub-sections, fixed and for you for a full make', () => {
    const r = resultOf([part('A', 'ready', 4, 2), part('B', 'ready', 2, 3)], 6, fs, null, true);
    expect(r.nums.map((x) => `${x.n} ${x.word}`)).toEqual(['2 parts', '6 items', '5 sub-sections', '2 fixed', '1 for you']);
    expect(r.forYou).toBe(1);
  });
  it('counts the parts made again and not for a change in words', () => {
    const r = resultOf([part('A', 'ready', 1), part('B', 'ready', 1), part('C', 'ready', 1)], 3, [], new Set(['B']), false);
    expect(r.nums.map((x) => `${x.n} ${x.word}`)).toEqual(['1 parts made again', '2 parts unchanged']);
  });
});
