import { describe, expect, it } from 'vitest';
import type { Value } from '../api/types';
import { earlierWords, filterValues, groupByThing, reviewLink, showOf, valueMark, whyWords, worthALook } from './valuesView';

const value = (thing: string, attribute: string, v: string, over: Partial<Value> = {}): Value =>
  ({ key: `${thing}.${attribute}`.toLowerCase(), thing, attribute, value: v, status: '', reason: '', fact_ids: [], sources: [], other: [], earlier: [], entry_id: null, conflict: null, ...over }) as unknown as Value;

const list = [
  value('Buyer', 'Contact', 'Renee', { other: [{ value: 'Kevin', why: 'listed', fact_ids: [] }] }),
  value('Buyer', 'Phone', '919'),
  value('Users', 'Count', '60', { conflict: { status: 'open' } as Value['conflict'] }),
  value('Users', 'Limited', '17', { status: 'needs_review', conflict: { status: 'resolved' } as Value['conflict'] }),
  value('Award', 'Date', '2027-01-02', { status: 'under_review', review: 'd:team1' }),
  value('Proposal', 'Page limit', '', { status: 'several' }),
];

describe('filterValues', () => {
  it('searches the thing, the attribute and the value', () => {
    expect(filterValues(list, 'renee', 'all').map((v) => v.attribute)).toEqual(['Contact']);
    expect(filterValues(list, ' users ', 'all')).toHaveLength(2);
    expect(filterValues(list, '17', 'all').map((v) => v.attribute)).toEqual(['Limited']);
    expect(filterValues(list, 'users.count', 'all').map((v) => v.attribute)).toEqual(['Count']);
  });

  it('shows the values with other stated values, an open conflict, or needing review', () => {
    expect(filterValues(list, '', 'other').map((v) => v.attribute)).toEqual(['Contact']);
    expect(filterValues(list, '', 'conflict').map((v) => v.attribute)).toEqual(['Count']);
    expect(filterValues(list, '', 'review').map((v) => v.attribute)).toEqual(['Limited', 'Date']); // a team value under review too, not several
  });

  it('reads the filter from the URL, and falls back to all', () => {
    expect(showOf('conflict')).toBe('conflict');
    expect(showOf('nonsense')).toBe('all');
    expect(showOf(null)).toBe('all');
  });
});

describe('groupByThing', () => {
  it('groups in the order the things appear', () => {
    expect(groupByThing(list).map(([thing, vs]) => [thing, vs.length])).toEqual([['Buyer', 2], ['Users', 2], ['Award', 1], ['Proposal', 1]]);
  });
});

describe('why another value did not win', () => {
  it('is a word, and an unknown reason is shown as it is', () => {
    expect(whyWords('open')).toBe('disagrees');
    expect(whyWords('listed')).toBe('also listed');
    expect(whyWords('odd')).toBe('odd');
    expect(worthALook('open')).toBe(true);
    expect(worthALook('listed')).toBe(false);
  });
});

describe('a team value under review and a key with several values', () => {
  it('links a value under review to its team conflict, and nothing else', () => {
    expect(reviewLink('b1', { status: 'under_review', review: 'd:team1' })).toBe('/bids/b1/conflicts?id=d%3Ateam1');
    expect(reviewLink('b1', { status: 'decided', review: null })).toBeNull();
    expect(reviewLink('b1', { status: 'under_review', review: null })).toBeNull();
  });

  it('marks what a summary row cites when the value is under review or has several values', () => {
    expect(valueMark('b1', list, 'award.date')).toEqual({ status: 'under_review', label: 'Under review', to: '/bids/b1/conflicts?id=d%3Ateam1' });
    expect(valueMark('b1', list, 'proposal.page limit')).toEqual({ status: 'several', label: 'Several values', to: '/bids/b1/values?q=proposal.page%20limit' });
    expect(valueMark('b1', list, 'buyer.phone')).toBeNull();
    expect(valueMark('b1', undefined, 'award.date')).toBeNull();
  });

  it('words an earlier value with who set it, when, why and the document that retired it', () => {
    expect(earlierWords({ source: 'ui', at: '2026-12-05T08:30:05Z', reason: 'The buyer said so', retired_by: 'Addendum 1' }))
      .toBe('Set by you on 5 Dec 2026 \u00b7 The buyer said so \u00b7 Retired by Addendum 1');
    expect(earlierWords({ source: 'chat', at: '2026-12-05T08:30:05Z', reason: '', retired_by: '' })).toBe('Set by the chat on 5 Dec 2026');
    expect(earlierWords({ source: '', at: '', reason: '', retired_by: '' })).toBe('From the documents');
    expect(whyWords('several in one document')).toBe('one of several in one document');
  });
});
