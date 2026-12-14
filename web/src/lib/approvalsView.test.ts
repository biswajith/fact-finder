import { describe, expect, it } from 'vitest';
import type { Approval } from '../api/types';
import { approvalsLine } from './approvalsView';

const a = (bid: string, id: string) => ({ bid_id: bid, bid_name: bid, conflict: { id } }) as unknown as Approval;

describe('the approver\'s line', () => {
  it('says how to pick a role when there is none', () => {
    expect(approvalsLine(null, [])).toBe("Pick a role under Acting as and I'll show the exceptions waiting for that role.");
  });

  it('says nothing is waiting for the role', () => {
    expect(approvalsLine('CFO', [])).toBe('Nothing is waiting for the CFO.');
  });

  it('counts exceptions and the bids they are in, in the singular and the plural', () => {
    expect(approvalsLine('CFO', [a('x', 'c1')])).toBe('You have 1 exception to approve across 1 bid.');
    expect(approvalsLine('CFO', [a('x', 'c1'), a('x', 'c2'), a('y', 'c3')])).toBe('You have 3 exceptions to approve across 2 bids.');
  });
});
