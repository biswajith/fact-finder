import { describe, expect, it } from 'vitest';
import { outlineProgress } from './outlineProgress';

describe('outlineProgress', () => {
  const run = [
    'Step 1 of 4: Reading what the buyer asks for',
    'Reading the bid: 230 items to place',
    'Step 2 of 4: Finding the parts of the response',
    'Part 1 of 3: Cover letter',
    'Step 3 of 4: Writing what goes in each part',
    'Written: Pricing (1 of 3)',
  ];

  it('puts each line under the step whose head came before it, the last step current while the tool runs, and the steps ahead as numbers', () => {
    const p = outlineProgress(run, true);
    expect(p.steps.map((s) => [s.k, s.n, s.name, s.state])).toEqual([
      [1, 4, 'Reading what the buyer asks for', 'done'],
      [2, 4, 'Finding the parts of the response', 'done'],
      [3, 4, 'Writing what goes in each part', 'current'],
    ]);
    expect(p.steps.map((s) => s.lines)).toEqual([['Reading the bid: 230 items to place'], ['Part 1 of 3: Cover letter'], ['Written: Pricing (1 of 3)']]);
    expect(p.ahead).toEqual([{ k: 4, n: 4 }]);
    expect(p.before).toEqual({ lines: [] });
  });

  it('marks every step done and nothing ahead once the tool has ended', () => {
    const p = outlineProgress(run, false);
    expect(p.steps.every((s) => s.state === 'done')).toBe(true);
    expect(p.ahead).toEqual([]);
  });

  it('keeps a run with no heads as plain lines, and treats a line that only looks like a head as a plain line', () => {
    const p = outlineProgress(['Checking the outline', 'Step two: later', ''], true);
    expect(p.steps).toEqual([]);
    expect(p.ahead).toEqual([]);
    expect(p.before.lines).toEqual(['Checking the outline', 'Step two: later']);
  });

  it('keeps lines before the first head apart', () => {
    const p = outlineProgress(['Starting', 'Step 1 of 1: Writing'], false);
    expect(p.before.lines).toEqual(['Starting']);
    expect(p.steps.map((s) => s.name)).toEqual(['Writing']);
  });
});
