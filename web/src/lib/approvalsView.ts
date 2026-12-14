// What the approver's list says about itself. Pure: no React, no fetching.
import type { Approval } from '../api/types';

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** The line the app writes above the approver's cards: with no role it says how to pick one; with a role, how much waits for it. */
export function approvalsLine(role: string | null, approvals: Approval[]): string {
  if (role === null) return "Pick a role under Acting as and I'll show the exceptions waiting for that role.";
  if (approvals.length === 0) return `Nothing is waiting for the ${role}.`;
  const bids = new Set(approvals.map((a) => a.bid_id)).size;
  return `You have ${count(approvals.length, 'exception', 'exceptions')} to approve across ${count(bids, 'bid', 'bids')}.`;
}
