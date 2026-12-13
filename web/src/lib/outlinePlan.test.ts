import { describe, expect, it } from 'vitest';
import type { OutlineItem } from '../api/types';
import { emptyPage, liveFromStored, type LivePart, type LiveState } from './outlineLive';
import {
  NO_PLAN_FILTER, bulkBody, openRows, changedLine, csvLines, csvText, orderedReqs, overLimit, pageLimit, planRows, planStats, previousOf, quickSelect, undoBodies, visibleRows,
  type PlanRow, type SectionRow,
} from './outlinePlan';

const item = (label: string, text: string, over: Partial<OutlineItem> = {}): OutlineItem => ({
  label, list: 'requirement', text, same_as: '', main: 'S1', places: ['S1'], status: '', reason: '', heading: '', say: '', nothing_to_write: false, conflicts: [], fact_ids: [], ...over,
});
const part = (key: string, over: Partial<LivePart> = {}): LivePart => ({
  key, title: `Section ${key}.`, kind: 'section', proposed: false, limit: '', group: '', purpose: '', buyer_words: '', returned_as: [], tables: [], items: [], also: [], criteria: [],
  plan: null, plan_faults: [], guidance: [], budget: '', due: '', owner: '', owner_is_reviewer: false, reviewer: '', status: 'Not started', state: 'ready', ...over,
});
const outline = (parts: LivePart[], over: Partial<LiveState> = {}): LiveState => ({ ...liveFromStored({ ...emptyPage(), id: 'o_1' }), parts, ...over });

const S1 = part('S1', {
  owner: 'Ana', reviewer: 'Ana', owner_is_reviewer: true, budget: '14', limit: '12 pages', status: 'Writing', due: '2027-05-29',
  items: [item('R2', 'Say "hello"', { heading: '4.2 Objective' }), item('G1', 'Hold a certificate', { list: 'gate', heading: '4.2 Objective' }), item('R1', 'Offer a term', { heading: '4.1 Scope' })],
  criteria: [item('C1', 'Scored for realism', { list: 'criterion' })], also: [item('R9', 'Mentioned', { main: 'S2' })],
});
const S2 = part('S2', { title: 'Form B', kind: 'form', items: [item('R3', 'Price each gate')], budget: '3', limit: 'none given' });
const O = outline([S1, S2], { whole: [item('R7', 'Plain English', { main: 'whole' })], sending: [item('R8', 'Two printed copies')], left_out: [item('R4', 'Right to cancel', { reason: 'not ours to answer' })], owners: { whole: 'Jo', sending: '' } });
const numbers = { S1: 1, S2: 2 };
const rows = (): PlanRow[] => planRows(O, numbers);
const ids = (rs: PlanRow[]) => rs.map((r) => r.key);

describe('planRows', () => {
  it('lists the sections in order, then the whole response, packaging and sending and left out', () => {
    expect(ids(rows())).toEqual(['S1', 'S2', 'whole', 'sending', 'left']);
  });
  it('orders a section\'s requirements by the buyer\'s heading, a pass/fail condition first in its heading', () => {
    expect(orderedReqs(S1.items).map((r) => r.item.label)).toEqual(['R1', 'G1', 'R2']);
  });
  it('counts a section\'s pass/fail conditions and names what scores it', () => {
    const s = rows()[0] as SectionRow;
    expect([s.no, s.gates, s.scoredBy, s.also.map((a) => a.label)]).toEqual([1, 1, ['C1'], ['R9']]);
  });
  it('gives the groups their owners, and Left out none', () => {
    const g = rows().slice(2).map((r) => (r.t === 'group' ? r.owner : 'x'));
    expect(g).toEqual(['Jo', '', null]);
  });
});

describe('the filters', () => {
  it('keeps every row with no filter', () => {
    expect(ids(visibleRows(rows(), NO_PLAN_FILTER))).toEqual(['S1', 'S2', 'whole', 'sending', 'left']);
  });
  it('keeps the sections of one owner and drops the groups; "No owner" keeps the sections with none', () => {
    expect(ids(visibleRows(rows(), { ...NO_PLAN_FILTER, owner: 'Ana' }))).toEqual(['S1']);
    expect(ids(visibleRows(rows(), { ...NO_PLAN_FILTER, owner: '-' }))).toEqual(['S2']);
  });
  it('pass/fail only keeps those requirements and the sections that have one', () => {
    const got = visibleRows(rows(), { ...NO_PLAN_FILTER, gate: true });
    expect(ids(got)).toEqual(['S1']);
    expect(got[0].reqs.map((r) => r.item.label)).toEqual(['G1']);
    expect((got[0] as SectionRow).also).toEqual([]);
  });
  it('finds a requirement by its label, words, heading or reason, ignoring case', () => {
    expect(ids(visibleRows(rows(), { ...NO_PLAN_FILTER, q: 'PRICE' }))).toEqual(['S2']);
    expect(ids(visibleRows(rows(), { ...NO_PLAN_FILTER, q: '4.1 scope' }))).toEqual(['S1']);
    expect(ids(visibleRows(rows(), { ...NO_PLAN_FILTER, q: 'not ours' }))).toEqual(['left']);
    expect(visibleRows(rows(), { ...NO_PLAN_FILTER, q: 'zzz' })).toEqual([]);
  });
});

describe('which rows are open', () => {
  const all = () => rows();
  it('opens nothing at first, and only the rows the user opened', () => {
    expect([...openRows(all(), new Set(), NO_PLAN_FILTER, false)]).toEqual([]);
    expect([...openRows(all(), new Set(['S2', 'left']), NO_PLAN_FILTER, false)]).toEqual(['S2', 'left']);
  });
  it('ignores a fold key of a row that is not shown', () => {
    expect([...openRows(visibleRows(all(), { ...NO_PLAN_FILTER, owner: 'Ana' }), new Set(['S2']), { ...NO_PLAN_FILTER, owner: 'Ana' }, false)]).toEqual([]);
  });
  it('opens every row shown while a search or pass/fail is on, and the fold comes back when it is cleared', () => {
    const fold = new Set(['S2']);
    const f = { ...NO_PLAN_FILTER, q: 'term' };
    expect([...openRows(visibleRows(all(), f), fold, f, false)]).toEqual(['S1']);
    const g = { ...NO_PLAN_FILTER, gate: true };
    expect([...openRows(visibleRows(all(), g), fold, g, false)]).toEqual(['S1']);
    expect([...openRows(all(), fold, NO_PLAN_FILTER, false)]).toEqual(['S2']);
  });
  it('opens every row while the outline is made', () => {
    expect(openRows(all(), new Set(), NO_PLAN_FILTER, true).size).toBe(5);
  });
});

describe('quick selects', () => {
  const parts = [part('A', { owner: 'x', reviewer: 'y', status: 'Done' }), part('B'), part('C', { owner: 'x' })];
  it('picks all, no owner, no reviewer and not started', () => {
    expect(quickSelect(parts, 'all')).toEqual(['A', 'B', 'C']);
    expect(quickSelect(parts, 'noowner')).toEqual(['B']);
    expect(quickSelect(parts, 'noreviewer')).toEqual(['B', 'C']);
    expect(quickSelect(parts, 'notstarted')).toEqual(['B', 'C']);
  });
});

describe('the summary and the page limit', () => {
  it('counts owned, reviewed, self-review, dated, pages, requirements, pass/fail and statuses', () => {
    const s = planStats([S1, S2]);
    expect([s.sections, s.owned, s.reviewed, s.selfReview, s.dated, s.pages, s.requirements, s.gates]).toEqual([2, 1, 1, 1, 1, 17, 3, 1]);
    expect(s.status).toEqual({ 'Not started': 1, Writing: 1, 'In review': 0, Done: 0 });
  });
  it('reads a number of pages from a limit, and none from a limit without one', () => {
    expect([pageLimit('20 pages'), pageLimit('Maximum 5 Page'), pageLimit('none given'), pageLimit('')]).toEqual([20, 5, null, null]);
  });
  it('names the sections over their own numeric limit only', () => {
    expect(overLimit([S1, S2], numbers)).toEqual([{ key: 'S1', no: 1, title: 'Section S1', pages: 14, limit: 12 }]);
    expect(overLimit([{ ...S1, budget: '12' }, { ...S2, budget: '99' }], numbers)).toEqual([]);
  });
});

describe('the CSV', () => {
  it('has a head, then a line per requirement with its section\'s columns, and quotes a quote', () => {
    const lines = csvLines(rows());
    expect(lines[0]).toBe('"Section no","Section","Kind","Scored by","Page limit","Pages","Owner","Reviewer","Draft due","Status","Requirement","Pass/fail","Buyer\'s words","Buyer\'s heading"');
    expect(lines).toHaveLength(1 + 3 + 1 + 1 + 1 + 1);
    expect(lines[1]).toBe('"1","Section S1","Section","C1","12 pages","14","Ana","Ana","2027-05-29","Writing","R1","","Offer a term","4.1 Scope"');
    expect(lines[2]).toContain('"G1","yes"');
    expect(lines[3]).toContain('"Say ""hello"""');
    expect(lines[5]).toBe('"","Whole response","","","","","Jo","","","","R7","","Plain English",""');
  });
  it('gives a section with no requirement one line, and starts with a byte-order mark and ends with a line end', () => {
    const empty = planRows(outline([part('S9')]), { S9: 1 });
    expect(csvLines(empty).filter((l) => l.startsWith('"1"'))).toEqual(['"1","Section S9","Section","","","","","","","Not started","","","",""']);
    const t = csvText(rows());
    expect(t.startsWith('﻿"Section no"')).toBe(true);
    expect(t.endsWith('\r\n')).toBe(true);
  });
  it('writes only the rows it is given', () => {
    expect(csvLines(visibleRows(rows(), { ...NO_PLAN_FILTER, owner: '-' }))).toHaveLength(2);
  });
});

describe('a bulk change and its Undo', () => {
  const parts = [part('S1', { reviewer: 'Ana' }), part('S2'), part('S3', { reviewer: 'Ana' }), part('S4', { reviewer: 'Bo' })];
  it('sends one value for many sections', () => {
    expect(bulkBody('reviewer', ['S1', 'S2'], 'Jo')).toEqual({ parts: ['S1', 'S2'], set: { reviewer: 'Jo' } });
  });
  it('remembers what each section had and sends one call per distinct previous value', () => {
    const prev = previousOf(parts, ['S1', 'S2', 'S3', 'S4'], 'reviewer');
    expect(prev).toEqual({ S1: 'Ana', S2: '', S3: 'Ana', S4: 'Bo' });
    expect(undoBodies('reviewer', prev)).toEqual([
      { parts: ['S1', 'S3'], set: { reviewer: 'Ana' } }, { parts: ['S2'], set: { reviewer: '' } }, { parts: ['S4'], set: { reviewer: 'Bo' } },
    ]);
  });
  it('says what changed on which sections, in order', () => {
    expect(changedLine('owner', 'Jordan Lee', ['S6', 'S1', 'S4'], { S1: 1, S4: 4, S6: 6 })).toBe('Owner set to Jordan Lee on sections 1, 4, 6.');
    expect(changedLine('budget', '', ['S2'], { S2: 2 })).toBe('Pages cleared on section 2.');
  });
});

describe('planRows in a run', () => {
  const shape = (phase: 'read' | 'find' | 'place' | 'check' | 'finish') => ({ full: true, phase });
  const counting = (run: ReturnType<typeof shape> | null) => (planRows(O, numbers, run)[0] as SectionRow).counting;
  it('has final counts with no run, none yet before the items are placed, a growing count while they are, final ones from the check on', () => {
    expect([counting(null), counting(shape('find')), counting(shape('place')), counting(shape('check')), counting(shape('finish'))]).toEqual(['done', 'unknown', 'growing', 'done', 'done']);
  });
  it('counts a change in words as growing only on a part being placed again', () => {
    const change = { full: false, phase: '' as const };
    expect([countingFor(change, 'placing'), countingFor(change, 'ready')]).toEqual(['growing', 'done']);
  });
  it('shows a group only once it has an item (a full make), or from the check on', () => {
    const early = outline([S1], { whole: [], sending: [], left_out: [item('R4', 'Right to cancel')] });
    expect(ids(planRows(early, numbers, shape('place')))).toEqual(['S1', 'left']);
    expect(ids(planRows(early, numbers, shape('check')))).toEqual(['S1', 'whole', 'sending', 'left']);
    expect(ids(planRows(early, numbers, { full: false, phase: '' }))).toEqual(['S1', 'whole', 'sending', 'left']);
  });
});

const countingFor = (run: { full: boolean; phase: '' }, state: 'placing' | 'ready') => (planRows(outline([part('S1', { state })]), numbers, run)[0] as SectionRow).counting;
