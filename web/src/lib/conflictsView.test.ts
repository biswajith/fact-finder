import { describe, expect, it } from 'vitest';
import type { Conflict } from '../api/types';
import { answerOf, filterConflicts, isOpen, leadOf, openCount, originCounts, originLabel } from './conflictsView';

const c = (origin: string, status: string): Conflict => ({ id: `${origin}${status}`, origin, status, kind: '', title: '', fact_ids: [], options: [] }) as unknown as Conflict;
const list = [c('check', 'open'), c('check', 'resolved'), c('key', 'open'), c('ladder', 'resolved')];

describe('filterConflicts', () => {
  it('filters by origin and by status', () => {
    expect(filterConflicts(list, { origin: 'all', status: 'open' }).map((x) => x.origin)).toEqual(['check', 'key']);
    expect(filterConflicts(list, { origin: 'check', status: 'all' })).toHaveLength(2);
    expect(filterConflicts(list, { origin: 'ladder', status: 'open' })).toHaveLength(0);
    expect(filterConflicts(list, { origin: 'all', status: 'resolved' })).toHaveLength(2);
  });

  it('puts a plan that breaks a rule first and keeps the rest in the server\'s order', () => {
    const breach = { ...c('ladder', 'open'), id: 'b', reason: 'breaks a rule' } as Conflict;
    const got = filterConflicts([c('xref', 'open'), c('check', 'open'), breach, c('key', 'open')], { origin: 'all', status: 'open' });
    expect(got.map((x) => x.origin)).toEqual(['ladder', 'xref', 'check', 'key']);
  });

  it('counts the open ones and the open ones of each origin', () => {
    expect(openCount(list)).toBe(2);
    expect(originCounts(list, 'open')).toEqual({ check: 1, key: 1 });
    expect(isOpen({ status: 'needs_review' })).toBe(true);
  });
});

describe('words', () => {
  it('names an origin, and an unknown one by its own name', () => {
    expect(originLabel('key')).toBe('Value');
    expect(originLabel('team')).toBe('Team correction');
    expect(originLabel('other')).toBe('other');
  });

  it("gives the customer's answer as the option's label or their own words", () => {
    expect(answerOf({ resolution: { option: 0, label: 'Page 17', text: 'quoted' } })).toBe('Page 17');
    expect(answerOf({ resolution: { option: null, text: 'ask the buyer' } })).toBe('ask the buyer');
    expect(answerOf({ resolution: null })).toBe('your choice');
  });

  it("leads with what was found, else with what this kind of conflict is", () => {
    expect(leadOf({ description: 'Two dates.', meaning: 'Facts differ.' })).toBe('Two dates.');
    expect(leadOf({ description: '', meaning: 'Facts differ.' })).toBe('Facts differ.');
  });
});
