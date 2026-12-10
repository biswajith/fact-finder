import { describe, expect, it } from 'vitest';
import { buildOf, eventOf, eventsOf, num, readReport, reportOf, str } from './blobs';

describe('num and str', () => {
  it('give 0 and an empty string for anything of another type', () => {
    expect([num(3), num('3'), num(null), num(Number.NaN)]).toEqual([3, 0, 0, 0]);
    expect([str('a'), str(1), str(undefined)]).toEqual(['a', '', '']);
  });
});

describe('eventOf', () => {
  it('keeps the fields of the event and types the ones every event has', () => {
    expect(eventOf({ seq: 4, event: 'tool', at: 'now', turn_id: 't1', name: 'search' })).toEqual({ seq: 4, event: 'tool', at: 'now', turn_id: 't1', name: 'search' });
  });

  it('defaults a missing or wrongly typed field and leaves out a record with no event name', () => {
    expect(eventOf({ event: 'turn_end', seq: 'x', at: 5, turn_id: 7 })).toEqual({ event: 'turn_end', seq: 0, at: '' });
    expect(eventOf({ seq: 1 })).toBeNull();
    expect(eventOf(null)).toBeNull();
    expect(eventOf('tool')).toBeNull();
  });

  it('is applied to every event of a session, skipping the ones it cannot read', () => {
    const events = eventsOf({ session: null, events: [{ event: 'a', seq: 1, at: '' }, { seq: 2 }, { event: 'b', seq: 3, at: '' }] });
    expect(events.map((e) => e.event)).toEqual(['a', 'b']);
  });
});

describe('reportOf', () => {
  it('reads what a document build counted', () => {
    const r = reportOf({ pages: 4, facts: 9, votes: 27, seconds: { total: 12.5 }, facts_votes_agreed: 8, facts_votes_split: 1 });
    expect(r).toEqual({ pages: 4, facts: 9, votes: 27, seconds: { total: 12.5 }, facts_votes_agreed: 8, facts_votes_split: 1 });
  });

  it('gives 0 for a missing or wrongly typed field, never a crash', () => {
    const none = { pages: 0, facts: 0, votes: 0, seconds: { total: 0 }, facts_votes_agreed: 0, facts_votes_split: 0 };
    expect(reportOf({})).toEqual(none);
    expect(reportOf(null)).toEqual(none);
    expect(reportOf({ pages: 'many', seconds: 3, facts: null })).toEqual(none);
  });
});

describe('buildOf', () => {
  it('reads the counts and the documents', () => {
    expect(buildOf({ facts: 5, pages: 2, documents: [{ doc_no: 1, doc_id: 'd1', playbook: 'rfp', facts: 5 }] }))
      .toEqual({ facts: 5, pages: 2, documents: [{ doc_no: 1, doc_id: 'd1', playbook: 'rfp', facts: 5 }] });
  });

  it('is null when the bid has no build report, and defaults what a record leaves out', () => {
    expect(buildOf(null)).toBeNull();
    expect(buildOf([])).toBeNull();
    expect(buildOf({ documents: [7, { doc_no: 'x' }] })).toEqual({ facts: 0, pages: 0, documents: [{ doc_no: 0, doc_id: '', playbook: '', facts: 0 }, { doc_no: 0, doc_id: '', playbook: '', facts: 0 }] });
  });
});

describe('readReport', () => {
  it('reads the build and each document row, and keeps the rest', () => {
    const r = readReport({
      build: { facts: 2, pages: 1, documents: [] }, cards: [], cards_cost_usd: 0.5, model: 'm', problems: ['bad'],
      documents: [{ no: 1, doc_id: 'd1', calls: 3, input_tokens: 10, output_tokens: 2, cost_usd: null, report: { facts: 2 } }],
    });
    expect(r.build?.facts).toBe(2);
    expect(r.documents[0].report.facts).toBe(2);
    expect(r.documents[0].report.votes).toBe(0);
    expect([r.problems, r.model]).toEqual([['bad'], 'm']);
  });
});
