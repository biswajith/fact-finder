import { describe, expect, it } from 'vitest';
import type { OutlineGroup, OutlineInstruction, OutlineItem, OutlinePage, OutlinePagePart } from '../api/types';
import {
  MAKE_MESSAGE, NO_FILTER, addsToTitle, allRows, changeMessage, cleanTitle, conflictLabels, coverage, dueLine, factIdsByLabel, findIn, headlineOf, indexItems,
  instructionState, itemLine, madeLine, partTop, navSections, needsOf, partRowName, pointText, partNumbers, numberedTitle, statusOf,
  summaryBars, onView, viewFromParams, withChatOpen, viewOfEntry, viewOfPlace, viewParams, withdrawMessage, type OutlineData,
} from './outlinePageView';

const text = (pieces: (string | { label: string })[]): string => pieces.map((x) => (typeof x === 'string' ? x : x.label)).join('');

const item = (over: Partial<OutlineItem> = {}): OutlineItem => ({
  label: 'R1', list: 'requirement', text: 'Keep a help desk', same_as: '', main: 'S1', places: ['S1'], status: '', reason: '', say: '',
  nothing_to_write: false, conflicts: [], fact_ids: [], ...over,
});
const part = (over: Partial<OutlinePagePart> = {}): OutlinePagePart => ({
  key: 'S1', title: '1 Technical', kind: 'section', proposed: false, limit: '', group: '', purpose: '', buyer_words: '', returned_as: [],
  tables: [], items: [], also: [], criteria: [], plan: null, plan_faults: [], guidance: [],
  budget: '', due: '', owner: '', owner_is_reviewer: false, reviewer: '', status: 'Not started', ...over,
});
const instruction = (over: Partial<OutlineInstruction> = {}): OutlineInstruction => ({
  id: 'I1', words: 'lead with the hours', source: 'words', at: '2026-12-05T09:00:00+00:00', state: 'applied', reason: '', did: [], guidance: [], withdrawn_at: '',
  ...over,
});
const group = (key: string, title: string, rules: OutlineItem[] = []): OutlineGroup => ({ key, title, parts: [], rules });

describe('the messages the page sends', () => {
  it('puts the customer\'s words after the change prefix', () => {
    expect(changeMessage('fold S2 into S1')).toBe('Change the outline: fold S2 into S1');
  });
  it('names the instruction to withdraw and quotes its words', () => {
    expect(withdrawMessage(instruction())).toBe('Withdraw my instruction I1 ("lead with the hours").');
  });
  it('asks for an outline of the whole response', () => {
    expect(MAKE_MESSAGE).toBe('Make an outline of the whole response.');
  });
});

describe('madeLine', () => {
  it('gives the day it was made and what it is about', () => {
    expect(madeLine('2026-12-06T10:00:00+00:00', 'the whole response')).toBe('Made 6 Dec 2026 · the whole response');
    expect(madeLine('2026-12-06T10:00:00+00:00', '')).toBe('Made 6 Dec 2026');
  });
});

describe('instructionState', () => {
  it('says applied, withdrawn, or not applied with the reason', () => {
    expect(instructionState(instruction())).toBe('Applied');
    expect(instructionState(instruction({ state: 'withdrawn', withdrawn_at: '2026-12-07T15:30:00+00:00' }))).toBe('Withdrawn on 7 Dec 2026');
    expect(instructionState(instruction({ state: 'withdrawn' }))).toBe('Withdrawn');
    expect(instructionState(instruction({ state: 'not applied', reason: 'no such part' }))).toBe('Not applied: no such part');
    expect(instructionState(instruction({ state: 'not applied' }))).toBe('Not applied');
  });
});

describe('dueLine', () => {
  it('says where the due date comes from', () => {
    expect(dueLine({ value: '14 April 2027', source: 'team', doc: '', set_on: '2026-12-01' })).toBe('Due: 14 April 2027 (set by the team on 1 Dec 2026)');
    expect(dueLine({ value: '14 April 2027', source: 'team', doc: '', set_on: '' })).toBe('Due: 14 April 2027 (set by the team)');
    expect(dueLine({ value: '14 April 2027', source: 'document', doc: 'RFP', set_on: '' })).toBe('Due: 14 April 2027 (RFP)');
    expect(dueLine({ value: '14 April 2027', source: 'document', doc: '', set_on: '' })).toBe('Due: 14 April 2027');
    expect(dueLine({ value: '14 April 2027', source: 'internal', doc: 'Deal notes', set_on: '' })).toBe('Due: 14 April 2027 (from our own records)');
  });
});

describe('itemLine', () => {
  it('gives the label and text, and marks a pass/fail condition with its twin, each label a piece of its own', () => {
    expect(itemLine(item())).toEqual([{ label: 'R1' }, ': Keep a help desk']);
    const gate = itemLine(item({ label: 'G1', list: 'gate', same_as: 'R5' }));
    expect(gate).toEqual([{ label: 'G1' }, ' (', 'pass/fail', ', ', 'same as ', { label: 'R5' }, ')', ': Keep a help desk']);
    expect(text(gate)).toBe('G1 (pass/fail, same as R5): Keep a help desk');
    expect(text(itemLine(item({ label: 'G2', list: 'gate' })))).toBe('G2 (pass/fail): Keep a help desk');
    expect(text(itemLine(item({ same_as: 'G3' })))).toBe('R1 (same as G3): Keep a help desk');
  });
});

describe('factIdsByLabel', () => {
  it('finds every label of the page with its facts, wherever the item is listed, and leaves out items with none', () => {
    const o = {
      parts: [part({ items: [item({ fact_ids: ['f_1'] })], also: [item({ label: 'R2', fact_ids: ['f_2', 'f_3'] })], criteria: [item({ label: 'C1', fact_ids: ['f_4'] })] })],
      groups: [{ ...group('V1', 'Volume 1'), rules: [item({ label: 'R6', fact_ids: ['f_6'] })] }],
      whole: [item({ label: 'R7', fact_ids: ['f_7'] })], whole_criteria: [item({ label: 'C2', fact_ids: ['f_8'] })],
      sending: [item({ label: 'R8', fact_ids: ['f_9'] })], left_out: [item({ label: 'R9', fact_ids: ['f_10'] })],
      no_response: [item({ label: 'R10', fact_ids: ['f_11'] })], not_criteria: [item({ label: 'C3', fact_ids: ['f_12'] })],
      not_placed: [item({ label: 'R11', fact_ids: ['f_13'] }), item({ label: 'R12' })],
    } as unknown as OutlinePage;
    expect(Object.fromEntries(factIdsByLabel(o))).toEqual({
      R1: ['f_1'], R2: ['f_2', 'f_3'], C1: ['f_4'], R6: ['f_6'], R7: ['f_7'], C2: ['f_8'], R8: ['f_9'], R9: ['f_10'], R10: ['f_11'], C3: ['f_12'], R11: ['f_13'],
    });
  });
});

const empty = { groups: [], whole: [], whole_criteria: [], sending: [], left_out: [], no_response: [], not_criteria: [], not_placed: [], conflicts: [] };
const data = (over: Partial<OutlineData> = {}): OutlineData => ({ parts: [], ...empty, ...over });

describe('headlineOf', () => {
  it('uses the headline the plan step wrote', () => {
    expect(headlineOf({ text: 'Describe the berth booking screen in detail, with a picture of it', labels: [], headline: 'Show the booking screen' })).toBe('Show the booking screen');
  });
  it('falls back to the first clause of the text, cut to eight words with an ellipsis', () => {
    expect(headlineOf({ text: 'Give the three-year term and the two renewal options, then say who may cancel', labels: [] })).toBe('Give the three-year term and the two renewal…');
    expect(headlineOf({ text: 'One two three four five six seven eight nine ten', labels: [] })).toBe('One two three four five six seven eight…');
  });
  it('keeps a short text whole, without the labels in brackets that the text ends with', () => {
    expect(headlineOf({ text: 'The berth booking screen (R1, R2)', labels: ['R1', 'R2'] })).toBe('The berth booking screen');
    expect(pointText({ text: 'The hours (see below)', labels: ['R1'] })).toBe('The hours (see below)');
    expect(headlineOf({ text: '  ', labels: [], headline: ' ' })).toBe('');
  });
});

describe('cleanTitle and partNumbers', () => {
  it('drops a trailing dot or colon, and numbers every part in order', () => {
    expect(cleanTitle(' 3. Pricing: ')).toBe('3. Pricing');
    expect(partNumbers([{ key: 'S1' }, { key: 'S2' }, { key: 'S3' }])).toEqual({ S1: 1, S2: 2, S3: 3 });
  });
});

describe('numberedTitle', () => {
  it('puts the part\'s place in the list before its clean title, whatever its key says, as the card and the nav both number', () => {
    const parts = [{ key: 'S1', title: 'Cover letter' }, { key: 'S3', title: 'Financial viability.' }, { key: 'S2', title: 'Pricing:' }];
    const numbers = partNumbers(parts);
    expect(parts.map((p) => numberedTitle(numbers[p.key] ?? 0, p.title))).toEqual(['1. Cover letter', '2. Financial viability', '3. Pricing']);
  });
});

describe('indexItems and statusOf', () => {
  const o = data({
    parts: [part({ key: 'S1', group: 'V1', items: [item()], also: [item({ label: 'R2', main: 'S2' })], criteria: [item({ label: 'C1', list: 'criterion', places: ['S1', 'S2'] })] }),
      part({ key: 'S2', items: [item({ label: 'R2', main: 'S2', places: ['S2', 'S1'] })] })],
    groups: [group('V1', 'Volume 1', [item({ label: 'R6', main: 'V1', places: ['V1'] })])],
    whole: [item({ label: 'R7', main: 'whole', places: ['whole'] })], left_out: [item({ label: 'R9', main: '', places: [] })],
    not_criteria: [item({ label: 'C3', list: 'criterion', main: '', places: [] })],
  });
  const index = indexItems(o);
  it('gives each label one entry with where it sits and who mentions it', () => {
    expect(index.get('R1')).toMatchObject({ place: 'parts', main: 'S1', also: [] });
    expect(index.get('R2')).toMatchObject({ place: 'parts', main: 'S2', also: ['S1'] });
    expect(index.get('R6')).toMatchObject({ place: 'group', main: 'V1' });
    expect(index.get('R7')).toMatchObject({ place: 'whole', main: 'whole' });
    expect(index.get('C1')).toMatchObject({ place: 'c-parts', main: '', also: ['S1', 'S2'] });
    expect(index.get('C3')?.place).toBe('c-not');
    expect([...index.values()].map(statusOf)).toEqual(['answered', 'answered', 'volume rule', 'whole', 'left out', 'scored', 'not a criterion']);
  });
  it('finds the view that holds an item, a place key or a volume', () => {
    expect(viewOfEntry(index.get('R2')!, o)).toEqual({ t: 'part', key: 'S2' });
    expect(viewOfEntry(index.get('R9')!, o)).toEqual({ t: 'left', tab: 'left' });
    expect(viewOfEntry(index.get('C3')!, o)).toEqual({ t: 'left', tab: 'not' });
    expect(viewOfEntry(index.get('C1')!, o)).toEqual({ t: 'part', key: 'S1' });
    expect(viewOfEntry(index.get('R7')!, o)).toEqual({ t: 'whole' });
    expect(viewOfPlace('V1', o)).toEqual({ t: 'part', key: 'S1' });
    expect(viewOfPlace('nowhere', o)).toEqual({ t: 'needs' });
  });
  it('counts where every item went, and leaves out the volume-rule segment when no item is one', () => {
    const bars = summaryBars(index);
    expect(bars.items.segments.map((s) => [s.place, s.n])).toEqual([['parts', 2], ['whole', 1], ['group', 1], ['sending', 0], ['left', 1], ['none', 0], ['notplaced', 0]]);
    expect(bars.items.total).toBe(5);
    expect(bars.criteria.segments.map((s) => [s.place, s.n])).toEqual([['c-parts', 1], ['c-whole', 0], ['c-not', 1]]);
    expect(summaryBars(indexItems(data())).items.segments.map((s) => s.place)).not.toContain('group');
  });
  it('lists every item for All items, filtered by type, status, conflict and words, in label order', () => {
    const labels = (f: Partial<typeof NO_FILTER>) => allRows(index, conflictLabels([{ labels: ['R2'] }]), { ...NO_FILTER, ...f }).map((e) => e.item.label);
    expect(labels({})).toEqual(['C1', 'C3', 'R1', 'R2', 'R6', 'R7', 'R9']);
    expect(labels({ types: ['criterion'] })).toEqual(['C1', 'C3']);
    expect(labels({ statuses: ['left out', 'whole'] })).toEqual(['R7', 'R9']);
    expect(labels({ onlyConflict: true })).toEqual(['R2']);
    expect(labels({ q: 'HELP desk' })).toEqual(['C1', 'C3', 'R1', 'R2', 'R6', 'R7', 'R9']);
    expect(labels({ q: 'nothing like this' })).toEqual([]);
    expect(labels({ q: 'r9' })).toEqual(['R9']);
  });
  it('lets the words of the filter match the sub-section an item sits in', () => {
    const subOf = new Map([['R1', '1.1 Rollout schedule'], ['R2', 'Whole part']]);
    const rows = (q: string) => allRows(index, new Set(), { ...NO_FILTER, q }, subOf).map((e) => e.item.label);
    expect(rows('rollout')).toEqual(['R1']);
    expect(rows('1.1')).toEqual(['R1']);
    expect(rows('whole part')).toEqual(['R2']);
  });
  it('finds parts by title and items by label or words; a label needs a digit to match by its start', () => {
    const found = (q: string) => findIn(o, index, q);
    expect(found('S2').parts.map((p) => p.key)).toEqual(['S2']);
    expect(found('R1').items.map((e) => e.item.label)).toEqual(['R1']);
    expect(found('keep').items).toHaveLength(index.size);
    expect(found('r').items).toEqual([]);
    expect(found('').items).toEqual([]);
  });
  it('finds a part by the title of one of its sub-sections, without the buyer\'s own number', () => {
    const split = { decision: 'split' as const, reason: '', at_part_level: [], subsections: [{ title: '4.1. Rollout schedule', labels: [], proposed: false }] };
    const withSub = part({ key: 'S5', title: 'Delivery', plan: { what_it_is: '', must_show: [], risks: [], split } });
    const found = (q: string) => findIn({ parts: [withSub, part({ key: 'S6', title: 'Other' })] }, new Map(), q).parts.map((p) => p.key);
    expect(found('rollout')).toEqual(['S5']);
    expect(found('4.1')).toEqual([]);
    expect(found('zzz')).toEqual([]);
  });
});

describe('the views in the URL', () => {
  const keys = ['S1', 'S2'];
  it('writes and reads each view', () => {
    for (const v of [{ t: 'needs' }, { t: 'summary' }, { t: 'instr' }, { t: 'all' }, { t: 'whole' }, { t: 'sending' }, { t: 'drafting' }, { t: 'fixed' }, { t: 'left', tab: 'none' }, { t: 'part', key: 'S2' }] as const) {
      const p = viewParams(v);
      expect(viewFromParams(p.view, p.tab ?? null, keys)).toEqual(v);
    }
    expect(viewParams({ t: 'instr' })).toEqual({ view: 'instructions' });
    expect(viewParams({ t: 'left', tab: 'placed' })).toEqual({ view: 'leftout', tab: 'placed' });
  });
  it('knows no view for a missing word, an unknown word or a part the outline does not have; an unknown tab is the first', () => {
    expect(viewFromParams(null, null, keys)).toBeNull();
    expect(viewFromParams('nonsense', null, keys)).toBeNull();
    expect(viewFromParams('part:S9', null, keys)).toBeNull();
    expect(viewFromParams('leftout', 'what', keys)).toEqual({ t: 'left', tab: 'left' });
  });
});

describe('onView and withChatOpen', () => {
  it('is on a view when the address names it, and for a left-out list on its tab', () => {
    expect(onView('?view=drafting', { t: 'drafting' })).toBe(true);
    expect(onView('?view=drafting&chat=1', { t: 'drafting' })).toBe(true);
    expect(onView('?view=needs', { t: 'drafting' })).toBe(false);
    expect(onView('', { t: 'needs' })).toBe(false);
    expect(onView('?view=part:S1', { t: 'part', key: 'S1' })).toBe(true);
    expect(onView('?view=part:S1', { t: 'part', key: 'S2' })).toBe(false);
    expect(onView('?view=leftout&tab=none', { t: 'left', tab: 'none' })).toBe(true);
    expect(onView('?view=leftout&tab=none', { t: 'left', tab: 'not' })).toBe(false);
    expect(onView('?view=leftout', { t: 'left', tab: 'left' })).toBe(true);
    expect(onView('?view=leftout', { t: 'left', tab: 'none' })).toBe(false);
  });
  it('sets chat=1 and keeps the rest', () => {
    expect(withChatOpen('?view=needs').toString()).toBe('view=needs&chat=1');
    expect(withChatOpen('?chat=0&view=all').toString()).toBe('chat=1&view=all');
  });
});

describe('partTop', () => {
  it('gives the number in the outline and the kind', () => {
    expect(partTop({ kind: 'section' }, 1)).toBe('Part 1 · Section');
    expect(partTop({ kind: 'form' }, 2)).toBe('Part 2 · Form');
  });
});

describe('navSections', () => {
  const p = (key: string, kind: string, group = ''): OutlinePagePart => part({ key, kind, group });
  it('lists every part in the outline order under one heading, whatever its kind or group', () => {
    const s = navSections({ parts: [p('S1', 'section'), p('S2', 'form', 'V1'), p('S4', 'attachment'), p('S3', 'section', 'V1')] });
    expect(s.map((x) => [x.heading, x.parts.map((y) => y.key)])).toEqual([['The response', ['S1', 'S2', 'S4', 'S3']]]);
    expect(navSections({ parts: [] })).toEqual([]);
  });
});

describe('needsOf and coverage', () => {
  it('counts what needs the user', () => {
    const q = { finding: 'M1' } as OutlinePage['questions'][number];
    expect(needsOf({ questions: [q], conflicts: [], left_out: [item(), item({ label: 'R2' })], not_placed: [item({ label: 'R3' })] })).toEqual({ questions: 1, conflicts: 0, leftOut: 2, notPlaced: 1, total: 4 });
  });
  it('says how many of a part\'s items a point covers and which none does', () => {
    const p = part({ items: [item(), item({ label: 'R2' })], plan: { what_it_is: '', must_show: [{ text: 'a', labels: ['R1'], headline: '' }], risks: [], split: { decision: '', reason: '', at_part_level: [], subsections: [] } } });
    expect(coverage(p)).toMatchObject({ covered: 1, missing: [{ label: 'R2' }] });
    expect(coverage(part({ items: [item()] }))).toMatchObject({ covered: 0 });
  });
  it('says whether "what it is" adds to the title, and names a part row for a screen reader', () => {
    expect(addsToTitle('Technical approach.', '1 Technical approach')).toBe(true);
    expect(addsToTitle('technical  approach', 'Technical approach:')).toBe(false);
    expect(addsToTitle('', 'Technical approach')).toBe(false);
    expect(partRowName({ title: '3. Pricing.', items: [1, 2], proposed: true }, 3, 1, 'waiting')).toBe('3. 3. Pricing, 2 items, waiting, has an open conflict, proposed by the assistant');
    expect(partRowName({ title: 'Form B', items: [1], proposed: false }, 0, 0, '')).toBe('Form B, 1 item');
  });
});
