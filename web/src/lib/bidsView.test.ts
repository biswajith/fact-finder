import { describe, expect, it } from 'vitest';
import type { Bid, BidSummary } from '../api/types';
import { bidStatus, dayLabel, filterBids, homeSteps, isBuilt } from './bidsView';

const row = (over: Partial<BidSummary>): BidSummary => ({ bid_id: 'a', name: 'A', customer: '', due: null, run: '', documents: 0, facts: 0, modified: '2027-03-05T10:00:00+00:00', ...over });

describe('the bids list', () => {
  it('is Read once there are facts, Documents before', () => {
    expect(bidStatus(row({ facts: 12 }))).toBe('read');
    expect(bidStatus(row({}))).toBe('documents');
  });

  it('finds a bid by its name or its customer, in any case', () => {
    const rows = [row({ bid_id: 'a', name: 'Transit Hub CCTV', customer: 'Albany' }), row({ bid_id: 'b', name: 'Durham ERP', customer: 'City of Durham' })];
    expect(filterBids(rows, ' durham ').map((r) => r.bid_id)).toEqual(['b']);
    expect(filterBids(rows, 'ALBANY').map((r) => r.bid_id)).toEqual(['a']);
    expect(filterBids(rows, '')).toBe(rows);
  });

  it('writes a day, and nothing for a bad time', () => {
    expect(dayLabel('2027-03-05T10:00:00+00:00')).toBe('5 Mar 2027');
    expect(dayLabel('2026-09-30T23:30:00+00:00')).toBe('30 Sep 2026');
    expect(dayLabel('not a date')).toBe('');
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
