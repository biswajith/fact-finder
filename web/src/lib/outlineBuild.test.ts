import { describe, expect, it } from 'vitest';
import type { OutlinePlan } from '../api/types';
import {
  applyBuild, compareParts, countsLine, draftParts, emptyDraft, findingState, findingsInOrder, outsideItems, partCounts,
  type BuildItem, type BuildPart, type OutlineDraft,
} from './outlineBuild';

const part = (key: string, title: string, over: Partial<BuildPart> = {}): BuildPart => ({ key, title, group: '', added: false, purpose: '', ...over });
const item = (label: string, main: string, over: Partial<BuildItem> = {}): BuildItem =>
  ({ label, text: `${label} words`, list: 'requirement', main, also: [], where: main ? 'part' : 'not_placed', ...over });
const plan: OutlinePlan = { what_it_is: 'The prices', must_show: [{ text: 'A fee per gate', labels: ['R2'] }], risks: [], split: { decision: '', reason: '', at_part_level: [], subsections: [] } };

const run = (events: { kind: string }[]): OutlineDraft => events.reduce(applyBuild, emptyDraft());
const PARTS = { kind: 'parts', parts: [part('S1', 'Technical'), part('S2', 'Pricing'), part('S3', 'Case studies', { added: true })] };

describe('applyBuild', () => {
  it('keeps the counts and the buyer\'s titles, and ignores a kind it does not know', () => {
    const d = run([{ kind: 'read', counts: { requirements: 198, gates: 10, criteria: 32, rules: 34 } }, { kind: 'prescribed', titles: ['Technical', 'Pricing'] }, { kind: 'shrug' }] as { kind: string }[]);
    expect(d.counts).toEqual({ requirements: 198, gates: 10, criteria: 32, rules: 34 });
    expect(d.prescribed).toEqual(['Technical', 'Pricing']);
    const same = applyBuild(d, { kind: 'shrug' });
    expect(same).toBe(d);
  });

  it('replaces the parts whole on every parts event and marks the new and changed ones', () => {
    const first = run([PARTS]);
    expect(first.parts.map((p) => p.key)).toEqual(['S1', 'S2', 'S3']);
    expect(first.changed).toEqual({ items: [], parts: ['S1', 'S2', 'S3'] });
    const merged = applyBuild(first, { kind: 'parts', parts: [part('S1', 'Technical and case studies'), part('S2', 'Pricing')] } as { kind: string });
    expect(merged.parts.map((p) => p.title)).toEqual(['Technical and case studies', 'Pricing']);
    expect(merged.changed.parts).toEqual(['S1']);
  });

  it('upserts items by label, moves a moved item last and marks it; one only reworded keeps its place unmarked', () => {
    const d = run([PARTS, { kind: 'items', items: [item('R1', 'S1'), item('R2', 'S1'), item('R3', 'S3')] }] as { kind: string }[]);
    expect(d.changed.items).toEqual(['R1', 'R2', 'R3']);
    const moved = applyBuild(d, { kind: 'items', items: [item('R2', 'S2', { also: ['S1'] }), item('R1', 'S1', { text: 'new words' })] } as { kind: string });
    expect(moved.items.map((x) => x.label)).toEqual(['R1', 'R3', 'R2']);
    expect(moved.items[0].text).toBe('new words');
    expect(moved.changed).toEqual({ items: ['R2'], parts: [] });
    const parts = draftParts(moved);
    expect(parts.map((p) => [p.part.key, p.main.map((x) => x.label), p.also.map((x) => x.label)])).toEqual([['S1', ['R1'], ['R2']], ['S2', ['R2'], []], ['S3', ['R3'], []]]);
  });

  it('keeps the items of a part that vanished under "not placed" until their next placement, with the outside places', () => {
    const d = run([PARTS, { kind: 'items', items: [item('R1', 'S1'), item('R3', 'S3'), item('R7', '', { where: 'whole' }), item('R9', '', { where: 'left_out' }), item('R11', '')] },
      { kind: 'parts', parts: [part('S1', 'Technical'), part('S2', 'Pricing')] }] as { kind: string }[]);
    expect(Object.fromEntries(Object.entries(outsideItems(d)).map(([k, xs]) => [k, xs.map((x) => x.label)]))).toEqual(
      { whole: ['R7'], left_out: ['R9'], no_response: [], sending: [], not_criteria: [], not_placed: ['R3', 'R11'] });
    const placed = applyBuild(d, { kind: 'items', items: [item('R3', 'S1')] } as { kind: string });
    expect(outsideItems(placed).not_placed.map((x) => x.label)).toEqual(['R11']);
    expect(draftParts(placed)[0].main.map((x) => x.label)).toEqual(['R1', 'R3']);
  });

  it('upserts findings by id and keeps written plans by part, marking the part written', () => {
    const d = run([PARTS,
      { kind: 'finding', id: 'F1', text: 'R2 asks for prices', state: 'open', did: [] },
      { kind: 'finding', id: 'F2', text: 'Two parts overlap', state: 'open', did: [] },
      { kind: 'finding', id: 'F1', text: 'R2 asks for prices', state: 'fixed', did: ['Moved R2 to Pricing'] },
      { kind: 'written', part: 'S2', plan }] as { kind: string }[]);
    expect(d.findings).toEqual([
      { id: 'F1', text: 'R2 asks for prices', state: 'fixed', did: ['Moved R2 to Pricing'] },
      { id: 'F2', text: 'Two parts overlap', state: 'open', did: [] },
    ]);
    expect(findingsInOrder(d.findings).map((f) => f.id)).toEqual(['F2', 'F1']);
    expect(d.written).toEqual({ S2: plan });
    expect(d.changed).toEqual({ items: [], parts: ['S2'] });
    expect(draftParts(d).map((p) => p.plan)).toEqual([null, plan, null]);
  });
});

describe('the words of the draft', () => {
  it('counts what the buyer asks for, one or many', () => {
    expect(countsLine({ requirements: 198, gates: 10, criteria: 32, rules: 34 })).toBe('198 requirements · 10 pass/fail conditions · 32 scoring criteria · 34 rules on submission and layout');
    expect(countsLine({ requirements: 1, gates: 1, criteria: 1, rules: 1 })).toBe('1 requirement · 1 pass/fail condition · 1 scoring criterion · 1 rule on submission and layout');
  });

  it('compares the parts with the buyer\'s by exact title only', () => {
    const parts = [part('S1', 'Technical'), part('S2', 'Pricing schedule'), part('S3', 'Case studies', { added: true })];
    expect(compareParts(['Technical', 'Pricing', 'Cover letter'], parts)).toEqual({ missing: ['Pricing', 'Cover letter'], added: 1 });
    expect(compareParts([], parts)).toEqual({ missing: [], added: 1 });
  });

  it('counts a part\'s items', () => {
    expect(partCounts(12, 3)).toBe('12 answered here · 3 mentioned');
    expect(partCounts(2, 0)).toBe('2 answered here');
    expect(partCounts(0, 1)).toBe('1 mentioned');
    expect(partCounts(0, 0)).toBe('Nothing placed yet');
  });

  it('says a finding\'s state in words', () => {
    expect(['open', 'fixed', 'question', 'left', 'not_settled', 'other'].map(findingState)).toEqual(['Open', 'Fixed', 'Question for you', 'Left', 'Not settled', 'other']);
  });
});
