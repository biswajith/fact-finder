// What the bids list and the bid home show, from what the API gives: no field here that the server does not send.
import type { Bid, BidSummary } from '../api/types';

export type BidStatus = 'read' | 'documents';

/** A bid is read once it has a fact list; until then it is documents being set up. */
export const bidStatus = (b: Pick<BidSummary, 'facts'>): BidStatus => (b.facts > 0 ? 'read' : 'documents');

/** Whether a bid has been read at least once: the same test everywhere (the server leaves `run` empty until then). */
export const isBuilt = (b: Pick<Bid, 'run'>): boolean => b.run !== '';

export function filterBids(rows: BidSummary[], query: string): BidSummary[] {
  const q = query.trim().toLowerCase();
  return q ? rows.filter((b) => `${b.name} ${b.customer}`.toLowerCase().includes(q)) : rows;
}

/** "5 Mar 2027" from an ISO time; an empty string for one that is not a date. */
export function dayLabel(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
}

export interface HomeStep { title: string; line: string; state: 'done' | 'current' | 'todo' }

const joined = (...parts: (string | null | undefined | false)[]): string => parts.filter(Boolean).join(', ');

/** The intake steps of a bid that has not been read yet, from its documents and (when known) the estimate of model calls. */
export function homeSteps(bid: Bid, calls: number | null): HomeStep[] {
  const docs = bid.documents;
  const confirmed = docs.filter((d) => d.confirmed).length;
  const gaps = docs.filter((d) => d.confirmed && d.missing.length).length;
  const detailsDone = bid.customer !== '';
  return [
    { title: 'Bid details', line: joined(bid.customer, bid.due && `due ${bid.due}`) || 'Name, customer, team', state: detailsDone ? 'done' : 'current' },
    {
      title: 'Documents', state: detailsDone ? 'current' : 'todo',
      line: docs.length ? joined(`${docs.length} added`, `${confirmed} confirmed`, gaps > 0 && `${gaps} need details`) : 'Upload and check each one',
    },
    { title: 'Call speakers', line: 'Known once the document types are confirmed', state: 'todo' },
    { title: 'Review and start', line: calls === null ? 'Order, cost, start' : `Estimated ${calls} model calls`, state: 'todo' },
    { title: 'Reading', line: 'Not started', state: 'todo' },
  ];
}
