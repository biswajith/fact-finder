import { describe, expect, it } from 'vitest';
import type { OutlinePlan } from '../api/types';
import {
  applyBuild, beatLine, countsLine, currentFinding, emptyDraft, lastBeat, outsideItems,
  type BuildItem, type BuildPart, type OutlineDraft,
} from './outlineBuild';

const part = (key: string, title: string, over: Partial<BuildPart> = {}): BuildPart => ({ key, title, group: '', added: false, purpose: '', ...over });
const item = (label: string, main: string, over: Partial<BuildItem> = {}): BuildItem =>
  ({ label, text: `${label} words`, list: 'requirement', main, also: [], where: main ? 'part' : 'not_placed', ...over });
const plan: OutlinePlan = { what_it_is: 'The prices', must_show: [{ headline: '', text: 'A fee per gate', labels: ['R2'] }], risks: [], split: { decision: '', reason: '', at_part_level: [], subsections: [] } };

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
  });

  it('keeps the items of a part that vanished under "not placed" until their next placement, with the outside places', () => {
    const d = run([PARTS, { kind: 'items', items: [item('R1', 'S1'), item('R3', 'S3'), item('R7', '', { where: 'whole' }), item('R9', '', { where: 'left_out' }), item('R11', '')] },
      { kind: 'parts', parts: [part('S1', 'Technical'), part('S2', 'Pricing')] }] as { kind: string }[]);
    expect(Object.fromEntries(Object.entries(outsideItems(d)).map(([k, xs]) => [k, xs.map((x) => x.label)]))).toEqual(
      { whole: ['R7'], left_out: ['R9'], no_response: [], sending: [], not_criteria: [], not_placed: ['R3', 'R11'] });
    const placed = applyBuild(d, { kind: 'items', items: [item('R3', 'S1')] } as { kind: string });
    expect(outsideItems(placed).not_placed.map((x) => x.label)).toEqual(['R11']);
  });

  it('upserts findings by id, naming the parts each names, and keeps written plans by part, marking the part written', () => {
    const d = run([PARTS,
      { kind: 'finding', id: 'F1', text: 'R2 asks for prices', state: 'open', did: [], parts: ['S1', 'S2'] },
      { kind: 'finding', id: 'F2', text: 'Two parts overlap', state: 'open', did: [] },
      { kind: 'finding', id: 'F1', text: 'R2 asks for prices', state: 'fixed', did: ['Moved R2 to Pricing'], parts: ['S1', 'S2'] },
      { kind: 'written', part: 'S2', plan }] as { kind: string }[]);
    expect(d.findings.map((f) => [f.id, f.state, f.did, f.parts])).toEqual([['F1', 'fixed', ['Moved R2 to Pricing'], ['S1', 'S2']], ['F2', 'open', [], []]]);
    expect(d.written).toEqual({ S2: plan });
    expect(d.changed).toEqual({ items: [], parts: ['S2'] });
  });

  it('counts the events it folded and leaves the draft alone for one it does not know', () => {
    expect(run([PARTS, { kind: 'items', items: [] }] as { kind: string }[]).seq).toBe(2);
  });
});

describe('the beats of a finding', () => {
  const find = (state: string, did: string[], text = 'R2 asks for prices') => ({ kind: 'finding', id: 'F1', text, state, did, parts: ['S2'] });
  const beats = (events: { kind: string }[]) => run(events).findings[0].beats.map((b) => [b.stage, b.text]);

  it('goes found, fixing (each thing done), fixed', () => {
    expect(beats([find('open', []), find('open', ['Moved R2']), find('open', ['Moved R2', 'Fixed the order']), find('fixed', ['Moved R2', 'Fixed the order'])])).toEqual([
      ['found', 'R2 asks for prices'], ['fixing', 'Moved R2'], ['fixing', 'Fixed the order'], ['fixed', 'Fixed the order'],
    ]);
  });

  it('does not tell the same beat twice, and tells "found" first when the first event it meets is already past it', () => {
    expect(beats([find('open', []), find('open', [])])).toEqual([['found', 'R2 asks for prices']]);
    expect(beats([find('fixed', ['Moved R2'])])).toEqual([['found', 'R2 asks for prices'], ['fixed', 'Moved R2']]);
  });

  it('asks you for a finding that is a question or left, and says so for one not settled', () => {
    expect(beats([find('open', []), find('question', [])])).toEqual([['found', 'R2 asks for prices'], ['asking', 'R2 asks for prices']]);
    expect(beats([find('left', [])]).at(-1)).toEqual(['asking', 'R2 asks for prices']);
    expect(beats([find('not_settled', [])]).at(-1)).toEqual(['unsettled', 'R2 asks for prices']);
  });

  it('puts first-person words around what is wrong, being done and done; the current finding is the open one that changed last', () => {
    const d = run([find('open', []), { ...find('open', ['Moved R2']), id: 'F2', text: 'Overlap' }, find('open', ['Moved R2'])]);
    expect(d.findings.map((f) => beatLine(lastBeat(f)))).toEqual(["I'm fixing this: Moved R2", "I'm fixing this: Moved R2"]);
    expect(currentFinding(d.findings)?.id).toBe('F1');
    expect(beatLine({ stage: 'fixed', text: 'Moved R2' })).toBe('Fixed: Moved R2');
    expect(beatLine({ stage: 'found', text: 'R2 asks' })).toBe('R2 asks');
    expect(currentFinding(run([find('fixed', ['x'])]).findings)).toBeUndefined();
  });
});

describe('the words of the draft', () => {
  it('counts what the buyer asks for, one or many', () => {
    expect(countsLine({ requirements: 198, gates: 10, criteria: 32, rules: 34 })).toBe('198 requirements · 10 pass/fail conditions · 32 scoring criteria · 34 rules on submission and layout');
    expect(countsLine({ requirements: 1, gates: 1, criteria: 1, rules: 1 })).toBe('1 requirement · 1 pass/fail condition · 1 scoring criterion · 1 rule on submission and layout');
  });
});
