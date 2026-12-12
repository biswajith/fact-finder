import { describe, expect, it } from 'vitest';
import type { OutlineItem, OutlinePlan } from '../api/types';
import { splitLine, splitOf, subCounts, subOfItems, subsMatching, subTitle, subsWord } from './outlineSubs';

const item = (label: string, list: OutlineItem['list'] = 'requirement', main = ''): OutlineItem => ({
  conflicts: [], fact_ids: [], heading: '', label, list, main, nothing_to_write: false, places: [], reason: '', same_as: '', say: '', status: '', text: `${label} text`,
});
const plan = (split: Partial<OutlinePlan['split']>): OutlinePlan => ({
  must_show: [], risks: [], what_it_is: '', split: { at_part_level: [], decision: 'split', reason: 'Two jobs.', subsections: [], ...split },
});
const sub = (title: string, labels: string[], proposed = false) => ({ title, labels, proposed });
const labels = (es: { item: OutlineItem }[]) => es.map((e) => e.item.label);

describe('splitOf', () => {
  const part = {
    key: 'S9',
    items: [item('R1'), item('R2'), item('R3'), item('R4')],
    also: [item('R7', 'requirement', 'S2'), item('R8', 'requirement', 'S3')],
    plan: plan({
      at_part_level: ['R1'],
      subsections: [sub('7.1. First topic', ['R2', 'C1', 'R7']), sub('Second topic', ['R3', 'R3', 'R404'], true)],
    }),
  };

  it('numbers the sub-sections by part and drops the buyer\'s own number from the title', () => {
    const sp = splitOf(part, 9)!;
    expect(sp.subs.map((x) => [x.id, x.no, x.title, x.proposed])).toEqual([['sub-S9-0', '9.1', 'First topic', false], ['sub-S9-1', '9.2', 'Second topic', true]]);
  });

  it('keeps an item the part only mentions in its group, flagged, and counts it', () => {
    const [first] = splitOf(part, 9)!.subs;
    expect(first.entries.map((e) => [e.item.label, e.also])).toEqual([['R2', false], ['R7', true]]);
    expect(first.entries[1].item.main).toBe('S2');
    expect(first.n).toBe(2);
  });

  it('leaves criteria out of the groups and the counts, and counts a repeated label once', () => {
    const sp = splitOf({ ...part, items: [...part.items, item('C1', 'criterion')] }, 9)!;
    expect(labels(sp.subs[0].entries)).toEqual(['R2', 'R7']);
    expect(sp.subs[1].n).toBe(1);
  });

  it('puts the items the plan names at part level in "For the whole part"', () => {
    expect(labels(splitOf(part, 9)!.whole)).toEqual(['R1']);
  });

  it('lists an own item that is in no group in the leftovers, so nothing is lost, and not a mentioned one', () => {
    const sp = splitOf(part, 9)!;
    expect(sp.rest.map((i) => i.label)).toEqual(['R4']);
    expect([...sp.placed].sort()).toEqual(['R1', 'R2', 'R3', 'R7']);
  });

  it('leads with the part key when the part has no number', () => {
    expect(splitOf(part, 0)!.subs[0].no).toBe('S9.1');
  });

  it('is null for a part with no sub-sections, and for a part whose plan has not arrived', () => {
    expect(splitOf({ ...part, plan: plan({ decision: 'no split', reason: 'One job.' }) }, 9)).toBeNull();
    expect(splitOf({ ...part, plan: null }, 9)).toBeNull();
  });
});

describe('subTitle', () => {
  it('drops a leading number of any depth, with or without a final dot, and nothing else', () => {
    expect(subTitle('7.1. Implementation Pricing')).toBe('Implementation Pricing');
    expect(subTitle(' 3.2.1 Hosting ')).toBe('Hosting');
    expect(subTitle('2 Scope')).toBe('Scope');
    expect(subTitle('24/7 support model')).toBe('24/7 support model');
    expect(subTitle('Phase 2 delivery')).toBe('Phase 2 delivery');
  });
});

describe('splitLine', () => {
  it('says how many sub-sections a split part has, and the reason', () => {
    expect(splitLine(plan({ subsections: [sub('A', []), sub('B', [])] }))).toEqual({ split: true, n: 2, reason: 'Two jobs.' });
  });
  it('says "not split" with the reason when the plan gives one, and nothing when it gives none or the plan is missing', () => {
    expect(splitLine(plan({ decision: 'no split', reason: 'One job.' }))).toEqual({ split: false, n: 0, reason: 'One job.' });
    expect(splitLine(plan({ decision: '', reason: '' }))).toBeNull();
    expect(splitLine(null)).toBeNull();
  });
});

describe('subsMatching', () => {
  const sp = splitOf({ key: 'K', items: [item('R1')], also: [], plan: plan({ subsections: [sub('Hosting and security', ['R1']), sub('Training', [])] }) }, 1);
  it('finds sub-sections by a word of the title, any case, and all of them for an empty find', () => {
    expect(subsMatching(sp, 'secur').map((x) => x.title)).toEqual(['Hosting and security']);
    expect(subsMatching(sp, '').length).toBe(2);
    expect(subsMatching(sp, 'nothing')).toEqual([]);
    expect(subsMatching(null, 'x')).toEqual([]);
  });
});

describe('subOfItems', () => {
  it('names the sub-section of each answered item in its own part, "Whole part" for part level, and skips mentioned items and unsplit parts', () => {
    const a = { key: 'A', items: [item('R1'), item('R2'), item('R3')], also: [item('R9', 'requirement', 'B')], plan: plan({ at_part_level: ['R1'], subsections: [sub('Topic', ['R2', 'R9'])] }) };
    const b = { key: 'B', items: [item('R9')], also: [], plan: plan({ decision: 'no split' }) };
    const m = subOfItems([a, b], { A: 1, B: 2 });
    expect(Object.fromEntries(m)).toEqual({ R1: 'Whole part', R2: '1.1 Topic' });
  });
});

describe('subCounts and subsWord', () => {
  it('counts the sub-sections of each split part only', () => {
    expect(subCounts([{ key: 'A', plan: plan({ subsections: [sub('x', []), sub('y', [])] }) }, { key: 'B', plan: plan({}) }, { key: 'C', plan: null }])).toEqual({ A: 2 });
  });
  it('says one sub-section and 3 sub-sections', () => {
    expect([subsWord(1), subsWord(3)]).toEqual(['1 sub-section', '3 sub-sections']);
  });
});
