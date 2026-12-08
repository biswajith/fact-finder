import { describe, expect, it } from 'vitest';
import type { OutlineGroup, OutlineInstruction, OutlineItem, OutlinePage, OutlinePagePart } from '../api/types';
import {
  MAKE_MESSAGE, alsoLine, changeMessage, dueLine, factIdsByLabel, groupedParts, instructionState, itemLine, madeLine, mustShowLine, partKind, pieceText,
  subsectionLine, withdrawMessage,
} from './outlinePageView';

const item = (over: Partial<OutlineItem> = {}): OutlineItem => ({
  label: 'R1', list: 'requirement', text: 'Keep a help desk', same_as: '', main: 'S1', places: ['S1'], status: '', reason: '', say: '',
  nothing_to_write: false, conflicts: [], fact_ids: [], ...over,
});
const part = (over: Partial<OutlinePagePart> = {}): OutlinePagePart => ({
  key: 'S1', title: '1 Technical', kind: 'section', proposed: false, limit: '', group: '', purpose: '', buyer_words: '', returned_as: [],
  tables: [], items: [], also: [], criteria: [], plan: null, plan_faults: [], guidance: [], ...over,
});
const instruction = (over: Partial<OutlineInstruction> = {}): OutlineInstruction => ({
  id: 'I1', words: 'lead with the hours', source: 'words', at: '2026-12-05T09:00:00+00:00', state: 'applied', reason: '', did: [], guidance: [], withdrawn_at: '',
  ...over,
});
const group = (key: string, title: string): OutlineGroup => ({ key, title, parts: [], rules: [] });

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

describe('itemLine and alsoLine', () => {
  it('gives the label and text, and marks a pass/fail condition with its twin, each label a piece of its own', () => {
    expect(itemLine(item())).toEqual([{ label: 'R1' }, ': Keep a help desk']);
    const gate = itemLine(item({ label: 'G1', list: 'gate', same_as: 'R5' }));
    expect(gate).toEqual([{ label: 'G1' }, ' (', 'pass/fail', ', ', 'same as ', { label: 'R5' }, ')', ': Keep a help desk']);
    expect(pieceText(gate)).toBe('G1 (pass/fail, same as R5): Keep a help desk');
    expect(pieceText(itemLine(item({ label: 'G2', list: 'gate' })))).toBe('G2 (pass/fail): Keep a help desk');
    expect(pieceText(itemLine(item({ same_as: 'G3' })))).toBe('R1 (same as G3): Keep a help desk');
  });
  it('says where an item only mentioned is answered in full, by the part\'s title', () => {
    const parts = [part(), part({ key: 'S2', title: 'Form B Pricing' })];
    expect(alsoLine(item({ main: 'S2' }), parts)).toEqual([{ label: 'R1' }, ': Keep a help desk', ', answered in full at Form B Pricing']);
    expect(pieceText(alsoLine(item({ main: 'whole' }), parts))).toBe('R1: Keep a help desk, answered in full at the whole response');
    expect(pieceText(alsoLine(item({ main: 'S9' }), parts))).toBe('R1: Keep a help desk, answered in full at S9');
  });
});

describe('mustShowLine, subsectionLine and partKind', () => {
  it('adds the labels a point is for, each a piece of its own', () => {
    expect(mustShowLine({ text: 'The hours', labels: ['R1', 'R2'] })).toEqual(['The hours (', { label: 'R1' }, ', ', { label: 'R2' }, ')']);
    expect(pieceText(mustShowLine({ text: 'The hours', labels: ['R1', 'R2'] }))).toBe('The hours (R1, R2)');
    expect(mustShowLine({ text: 'The hours', labels: [] })).toEqual(['The hours']);
  });
  it('names a subsection, says when we proposed it, and adds its labels', () => {
    expect(pieceText(subsectionLine({ title: 'Hours', proposed: true, labels: ['R1'] }))).toBe('Hours (proposed) (R1)');
    expect(subsectionLine({ title: 'Hours', proposed: false, labels: [] })).toEqual(['Hours']);
  });
  it('says the kind and whether we proposed the part', () => {
    expect(partKind(part())).toBe("section · the buyer's");
    expect(partKind(part({ kind: 'form', proposed: true }))).toBe('form · proposed');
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

describe('groupedParts', () => {
  it('puts each part under its group in order, then the parts of no group', () => {
    const s1 = part({ key: 'S1', group: 'V1' });
    const s2 = part({ key: 'S2', group: 'V2' });
    const s3 = part({ key: 'S3' });
    const s4 = part({ key: 'S4', group: 'V1' });
    const [v1, v2] = [group('V1', 'Volume 1'), group('V2', 'Volume 2')];
    expect(groupedParts([s1, s2, s3, s4], [v1, v2])).toEqual([{ group: v1, parts: [s1, s4] }, { group: v2, parts: [s2] }, { group: null, parts: [s3] }]);
  });
  it('keeps a group with no part, and adds no loose run when every part has a group', () => {
    const v1 = group('V1', 'Volume 1');
    expect(groupedParts([part({ group: 'V1' })], [v1, group('V2', 'Volume 2')]).map((g) => g.parts.length)).toEqual([1, 0]);
    expect(groupedParts([part()], [])).toEqual([{ group: null, parts: [part()] }]);
  });
});
