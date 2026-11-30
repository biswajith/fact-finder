import { describe, expect, it } from 'vitest';
import type { Bid } from '../api/types';
import { detailsOf, detailsPatch, withMember } from './detailsView';

const bid = { bid_id: 'a', name: 'A', deal_id: 'a', customer: 'Albany', due: '2027-07-15', precedence: null, team: [{ name: 'Tom', role: 'Bid manager' }],
  documents: [], order: [], playbooks: [], run: '' } as Bid;

describe('the bid details form', () => {
  it('sends nothing when nothing changed', () => {
    expect(detailsPatch(bid, detailsOf(bid))).toEqual({});
  });

  it('sends only the fields that changed, trimmed', () => {
    const now = { ...detailsOf(bid), name: ' Transit Hub ', due: null };
    expect(detailsPatch(bid, now)).toEqual({ name: 'Transit Hub', due: null });
  });

  it('sends the whole team when it changed', () => {
    const now = { ...detailsOf(bid), team: [...detailsOf(bid).team, { name: 'Dana', role: '' }] };
    expect(detailsPatch(bid, now)).toEqual({ team: [{ name: 'Tom', role: 'Bid manager' }, { name: 'Dana', role: '' }] });
  });

  it('adds a person once, whatever the case, and never an empty name', () => {
    const team = [{ name: 'Tom', role: 'Bid manager' }];
    expect(withMember(team, ' tom ', 'x')).toBe(team);
    expect(withMember(team, '  ', 'x')).toBe(team);
    expect(withMember(team, ' Dana ', ' Pricing ')).toEqual([...team, { name: 'Dana', role: 'Pricing' }]);
  });
});
