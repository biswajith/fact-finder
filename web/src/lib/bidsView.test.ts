import { describe, expect, it } from 'vitest';
import type { Bid, BidSummary } from '../api/types';
import { askAbout, bidLine, daysTo, dueLabel, dueBucket, dueText, filterBids, filtersQuery, groupByDue, homeSteps, isBuilt, isFiltered, isView, needsYou, parseFilters, sortBids, VIEWS, type Filters } from './bidsView';

const row = (over: Partial<BidSummary>): BidSummary => ({ bid_id: 'a', name: 'A', customer: '', due: null, run: '', documents: 0, facts: 0, modified: '2027-03-05T10:00:00+00:00',
  open_conflicts: null, state: 'documents', reading: null, status_line: '', pinned: false, ...over });

const TODAY = new Date(2026, 11, 8, 9, 0); // 8 Dec 2026, the reader's own time
const in_ = (days: number): string => { const d = new Date(Date.UTC(2026, 11, 8 + days)); return d.toISOString().slice(0, 10); };
const ago = (days: number): string => new Date(TODAY.getTime() - days * 86_400_000).toISOString();
const noFilters: Filters = { q: '', status: [], due: [], conflicts: false, sort: 'due' };

describe('due dates', () => {
  it('counts whole days from today, and says nothing for no date', () => {
    expect(daysTo(in_(12), TODAY)).toBe(12);
    expect(daysTo(in_(0), TODAY)).toBe(0);
    expect(daysTo(in_(-3), TODAY)).toBe(-3);
    expect(daysTo(null, TODAY)).toBeNull();
    expect(daysTo('soon', TODAY)).toBeNull();
  });

  it('puts a bid in its window', () => {
    const at = (n: number | null) => dueBucket(row({ due: n === null ? null : in_(n) }), TODAY);
    expect([at(-1), at(0), at(7), at(8), at(30), at(31), at(null)]).toEqual(['Overdue', 'This week', 'This week', 'This month', 'This month', 'Later', 'No date']);
  });

  it('writes the countdown, red once late', () => {
    expect(dueText(in_(20), TODAY)).toEqual({ text: 'in 20 days', tone: 'plain' });
    expect(dueText(in_(5), TODAY)).toEqual({ text: 'in 5 days', tone: 'soon' });
    expect(dueText(in_(1), TODAY)).toEqual({ text: 'in 1 day', tone: 'soon' });
    expect(dueText(in_(0), TODAY)).toEqual({ text: 'Due today', tone: 'soon' });
    expect(dueText(in_(-3), TODAY)).toEqual({ text: '3 days overdue', tone: 'late' });
    expect(dueText(null, TODAY)).toEqual({ text: 'No due date', tone: 'muted' });
  });
});

describe('the words on a bid', () => {
  it('prefers the line the code wrote, and says where a reading is when there is none', () => {
    expect(bidLine(row({ status_line: '2 gates open' }))).toBe('2 gates open');
    expect(bidLine(row({ state: 'reading', reading: { done: 3, of: 7 } as BidSummary['reading'] }))).toBe('Reading document 3 of 7');
    expect(bidLine(row({}))).toBe('');
  });

  it('writes the due pill of a card', () => {
    expect(dueLabel(in_(12), TODAY).text).toBe('Due in 12 days');
    expect(dueLabel(in_(0), TODAY).text).toBe('Due today');
    expect(dueLabel(in_(-2), TODAY).text).toBe('2 days overdue');
    expect(dueLabel(null, TODAY).text).toBe('No due date');
  });

  it('asks about the ready ones, up to the limit, and says what it left out', () => {
    const bids = [row({ bid_id: 'a', name: 'A', state: 'ready' }), row({ bid_id: 'b', name: 'B', state: 'reading' }), row({ bid_id: 'c', name: 'C', state: 'ready' })];
    expect(askAbout(bids, 5)).toEqual({ ids: ['a', 'c'], notice: 'B is still being read, so it was left out of the chat.' });
    expect(askAbout([bids[0], bids[2]], 5)).toEqual({ ids: ['a', 'c'], notice: null });
    expect(askAbout(bids, 1)).toMatchObject({ ids: [], notice: expect.stringContaining('Unselect 1') });
    expect(askAbout([bids[1]], 5)).toMatchObject({ ids: [], notice: 'B is still being read, so it cannot be added to the chat yet.' });
  });
});

describe('Needs you', () => {
  const rows = [
    row({ bid_id: 'later', name: 'Later', due: in_(90), modified: ago(1) }),
    row({ bid_id: 'soon', name: 'Soon', due: in_(10), modified: ago(37) }),
    row({ bid_id: 'late', name: 'Late', due: in_(-2), modified: ago(36) }),
    row({ bid_id: 'pin', name: 'Pin', due: in_(200), pinned: true, modified: ago(68) }),
    row({ bid_id: 'old', name: 'Old', modified: ago(98) }),
  ];

  it('lists pinned first, then what is due within 30 days soonest first, then the most recently changed, each once', () => {
    const out = needsYou(rows, 6, TODAY);
    expect(out.map((o) => o.bid.bid_id)).toEqual(['pin', 'late', 'soon', 'later', 'old']);
    expect(out.map((o) => o.why)).toEqual(['Pinned', '2 days overdue', 'Due in 10 days', 'Changed 1 day ago', 'Changed 98 days ago']);
  });

  it('stops at the limit', () => {
    expect(needsYou(rows, 2, TODAY).map((o) => o.bid.bid_id)).toEqual(['pin', 'late']);
  });
});

describe('the bids list', () => {
  const rows = [
    row({ bid_id: 'a', name: 'Transit Hub CCTV', customer: 'Albany', state: 'reading', due: in_(40) }),
    row({ bid_id: 'b', name: 'Durham ERP', customer: 'City of Durham', state: 'ready', open_conflicts: 2, due: in_(3) }),
    row({ bid_id: 'c', name: 'Caldera', customer: 'County', state: 'ready', open_conflicts: 0 }),
    row({ bid_id: 'd', name: 'Alder', customer: 'Borough', state: 'documents', due: in_(-1) }),
  ];
  const ids = (r: BidSummary[]) => r.map((x) => x.bid_id);

  it('finds a bid by its name or its customer, in any case', () => {
    expect(ids(filterBids(rows, { ...noFilters, q: ' durham ' }, TODAY))).toEqual(['b']);
    expect(ids(filterBids(rows, { ...noFilters, q: 'ALBANY' }, TODAY))).toEqual(['a']);
    expect(ids(filterBids(rows, noFilters, TODAY))).toEqual(['a', 'b', 'c', 'd']);
  });

  it('filters by state, by due window and by open conflicts, all together', () => {
    expect(ids(filterBids(rows, { ...noFilters, status: ['ready'] }, TODAY))).toEqual(['b', 'c']);
    expect(ids(filterBids(rows, { ...noFilters, due: ['Overdue', 'This week'] }, TODAY))).toEqual(['b', 'd']);
    expect(ids(filterBids(rows, { ...noFilters, due: ['No date'] }, TODAY))).toEqual(['c']);
    expect(ids(filterBids(rows, { ...noFilters, conflicts: true }, TODAY))).toEqual(['b']);
    expect(ids(filterBids(rows, { ...noFilters, status: ['ready'], conflicts: true, due: ['Later'] }, TODAY))).toEqual([]);
  });

  it('sorts by due date with no date last, by last change, and by name', () => {
    expect(ids(sortBids(rows, 'due'))).toEqual(['d', 'b', 'a', 'c']);
    expect(ids(sortBids(rows, 'name'))).toEqual(['d', 'c', 'b', 'a']);
    const changed = [row({ bid_id: 'x', modified: '2026-01-01T00:00:00+00:00' }), row({ bid_id: 'y', modified: '2026-02-01T00:00:00+00:00' })];
    expect(ids(sortBids(changed, 'changed'))).toEqual(['y', 'x']);
  });

  it('groups the sorted rows by due window and leaves empty windows out', () => {
    const groups = groupByDue(sortBids(rows, 'due'), TODAY);
    expect(groups.map((g) => [g.label, ids(g.rows)])).toEqual([['Overdue', ['d']], ['This week', ['b']], ['Later', ['a']], ['No date', ['c']]]);
  });

  it('keeps the filters in the query and reads them back, ignoring what it does not know', () => {
    const f: Filters = { q: 'dur', status: ['ready'], due: ['This week'], conflicts: true, sort: 'name' };
    expect(parseFilters(filtersQuery(f))).toEqual(f);
    expect(filtersQuery(noFilters).toString()).toBe('');
    expect(parseFilters(new URLSearchParams('status=bogus&due=Never&sort=zig'))).toEqual(noFilters);
  });

  it('knows which saved view the filters are', () => {
    const view = VIEWS[1].set;
    expect(isView({ ...noFilters, conflicts: true }, view)).toBe(true);
    expect(isView({ ...noFilters, conflicts: true, q: 'x' }, view)).toBe(false);
    expect(isView(noFilters, view)).toBe(false);
    expect(isFiltered(noFilters)).toBe(false);
    expect(isFiltered({ ...noFilters, due: ['Later'] })).toBe(true);
  });
});

const bid = (over: Partial<Bid>): Bid => ({
  bid_id: 'a', name: 'A', deal_id: 'a', customer: '', due: null, precedence: null, team: [], documents: [], order: [], playbooks: [], run: '', ...over,
});
const doc = (over: Record<string, unknown>) => ({ no: 1, doc_id: 'd', label: 'D', file_name: 'd.pdf', playbook: 'rfp', confirmed: false, speakers: [],
  speakers_confirmed: false, status: '', error: '', result: '', run: '', missing: [], pages: 1, proposed: {}, ...over }) as unknown as Bid['documents'][number];

describe('the bid home', () => {
  it('knows a bid is built when the server gave it a run', () => {
    expect(isBuilt(bid({ run: '_bids/a' }))).toBe(true);
    expect(isBuilt(bid({}))).toBe(false);
  });

  it('starts at the details of a bid with no customer', () => {
    const steps = homeSteps(bid({}), null);
    expect(steps.map((s) => s.state)).toEqual(['current', 'todo', 'todo', 'todo', 'todo']);
  });

  it('counts the documents and the ones that need details, and shows the estimate once known', () => {
    const b = bid({ customer: 'Albany', due: '2027-07-15', documents: [doc({ no: 1, confirmed: true }), doc({ no: 2, confirmed: true, missing: ['issue date missing'] }), doc({ no: 3 })] });
    const steps = homeSteps(b, 24);
    expect(steps[0]).toMatchObject({ line: 'Albany, due 2027-07-15', state: 'done' });
    expect(steps[1]).toMatchObject({ line: '3 added, 2 confirmed, 1 need details', state: 'current' });
    expect(steps[3].line).toBe('Estimated 24 model calls');
  });
});
