import { describe, expect, it } from 'vitest';
import type { Value } from '../api/types';
import { filterValues, groupByThing, showOf, whyWords, worthALook } from './valuesView';

const value = (thing: string, attribute: string, v: string, over: Partial<Value> = {}): Value =>
  ({ key: `${thing}.${attribute}`.toLowerCase(), thing, attribute, value: v, status: '', reason: '', fact_ids: [], sources: [], other: [], earlier: [], entry_id: null, conflict: null, ...over }) as unknown as Value;

const list = [
  value('Buyer', 'Contact', 'Renee', { other: [{ value: 'Kevin', why: 'listed' }] }),
  value('Buyer', 'Phone', '919'),
  value('Users', 'Count', '60', { conflict: { status: 'open' } as Value['conflict'] }),
  value('Users', 'Limited', '17', { status: 'needs_review', conflict: { status: 'resolved' } as Value['conflict'] }),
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
    expect(filterValues(list, '', 'review').map((v) => v.attribute)).toEqual(['Limited']);
  });

  it('reads the filter from the URL, and falls back to all', () => {
    expect(showOf('conflict')).toBe('conflict');
    expect(showOf('nonsense')).toBe('all');
    expect(showOf(null)).toBe('all');
  });
});

describe('groupByThing', () => {
  it('groups in the order the things appear', () => {
    expect(groupByThing(list).map(([thing, vs]) => [thing, vs.length])).toEqual([['Buyer', 2], ['Users', 2]]);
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
