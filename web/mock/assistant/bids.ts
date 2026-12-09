/** The bids the assistant knows about: Durham's real list, three mock-only ones, and forty-six more (manyBids.ts), fifty in all. */
import { bids as durhamBids, conflicts, type BidSummary } from '../durham';
import { GENERATED, type BidStatus } from './manyBids';

export type { BidStatus };

export interface MockBid extends BidSummary {
  short: string; mock: boolean;
  status: BidStatus; owner: string; shared: boolean; conflicts: number; ai: string; pinned: boolean;
}

/** The mock's "today": every countdown counts from here, so the briefing, the cards and the list agree. */
export const TODAY = new Date('2026-12-08T09:00:00');
export const daysTo = (iso: string) => Math.ceil((new Date(`${iso}T09:00:00`).getTime() - TODAY.getTime()) / 86400000);
const daysAgo = (n: number) => new Date(TODAY.getTime() - n * 86400000).toISOString();
export const daysSince = (iso: string) => Math.max(0, Math.floor((TODAY.getTime() - new Date(iso).getTime()) / 86400000));
export const dayLabel = (iso: string) => new Date(`${iso}T09:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

const SHORT: Record<string, string> = { 'transit-hub-cctv': 'Transit Hub CCTV', durham: 'Durham', caldera: 'Caldera', northgate: 'Northgate' };
const PINNED = ['transit-hub-cctv', 'durham', 'caldera'];

const base: BidSummary[] = [
  ...durhamBids,
  { bid_id: 'caldera', name: 'Caldera Water Treatment', customer: 'Caldera County', due: '2027-03-12', run: '', documents: 4, facts: 312, modified: '2026-12-01T10:00:00+00:00', pinned: false, state: 'ready', status_line: '' },
  { bid_id: 'northgate', name: 'Northgate Library Fit-out', customer: 'Northgate Borough Council', due: '2026-12-20', run: '', documents: 3, facts: 198, modified: '2026-12-03T09:30:00+00:00', pinned: false, state: 'ready', status_line: '' },
];
const META: Record<string, Pick<MockBid, 'status' | 'owner' | 'shared' | 'conflicts' | 'ai'>> = {
  'transit-hub-cctv': { status: 'Reading', owner: 'You', shared: false, conflicts: 0, ai: 'Reading document 3 of 7' },
  durham: { status: 'Submitted', owner: 'You', shared: false, conflicts: conflicts.filter((c) => c.status === 'open').length, ai: 'Ready for go/no-go · 2 gates open' },
  caldera: { status: 'Read', owner: 'You', shared: false, conflicts: 3, ai: 'Addendum 2 read · 2 dates moved' },
  northgate: { status: 'Read', owner: 'Marcus Webb', shared: true, conflicts: 1, ai: '2 must-knows not found · gates incomplete' },
};

const originals: MockBid[] = base.map((b) => ({
  ...b, ...META[b.bid_id], short: SHORT[b.bid_id] ?? b.name, mock: b.bid_id !== 'durham' && b.bid_id !== 'transit-hub-cctv', pinned: PINNED.includes(b.bid_id),
}));
const generated: MockBid[] = GENERATED.map((g) => ({
  bid_id: g.id, name: g.name, customer: g.customer, due: g.due, run: '', documents: g.docs, facts: g.facts, modified: daysAgo(g.ch),
  short: g.name, mock: true, status: g.status, owner: g.owner, shared: g.shared, conflicts: g.conflicts, ai: g.ai, pinned: false, state: 'ready', status_line: '',
}));

export const allBids: MockBid[] = [...originals, ...generated];
export const bidById = (id: string) => allBids.find((b) => b.bid_id === id);
export const shortName = (id: string) => bidById(id)?.short ?? id;
/** Still being read: the assistant cannot look in it yet. */
export const isRead = (id: string) => (bidById(id)?.facts ?? 0) > 0;
export const namesOf = (ids: string[]) => (ids.length <= 1 ? ids.map(shortName).join('') : `${ids.slice(0, -1).map(shortName).join(', ')} and ${shortName(ids[ids.length - 1])}`);

export const STATUSES: BidStatus[] = ['Reading', 'Read', 'Submitted', 'Won', 'Lost', 'No-bid'];
export const isOpen = (b: MockBid) => b.status === 'Reading' || b.status === 'Read';

export type Bucket = 'Overdue' | 'This week' | 'This month' | 'Later' | 'No date' | 'Closed';
export const BUCKETS: Bucket[] = ['Overdue', 'This week', 'This month', 'Later', 'No date', 'Closed'];
export function bucketOf(b: MockBid): Bucket {
  if (!isOpen(b)) return 'Closed';
  if (!b.due) return 'No date';
  const d = daysTo(b.due);
  return d < 0 ? 'Overdue' : d <= 7 ? 'This week' : d <= 30 ? 'This month' : 'Later';
}

/** "in 12 days", "3 days overdue" for an open bid; the date for a closed one. */
export function dueText(b: MockBid): { text: string; tone: 'late' | 'soon' | 'plain' | 'muted' } {
  if (!isOpen(b)) return { text: b.due ? dayLabel(b.due) : 'No date', tone: 'muted' };
  if (!b.due) return { text: 'No due date', tone: 'muted' };
  const d = daysTo(b.due);
  if (d < 0) return { text: `${-d} day${d === -1 ? '' : 's'} overdue`, tone: 'late' };
  if (d === 0) return { text: 'Due today', tone: 'soon' };
  return { text: `in ${d} day${d === 1 ? '' : 's'}`, tone: d <= 14 ? 'soon' : 'plain' };
}

/** What the home page's "Needs you" shows: pinned first, then open bids due within 30 days (or overdue), then the most recently changed. */
export function needsYou(pinned: ReadonlySet<string>, limit = 6): { bid: MockBid; why: string }[] {
  const out: { bid: MockBid; why: string }[] = [];
  const taken = new Set<string>();
  const take = (b: MockBid, why: string) => { if (out.length < limit && !taken.has(b.bid_id)) { taken.add(b.bid_id); out.push({ bid: b, why }); } };
  allBids.filter((b) => pinned.has(b.bid_id)).forEach((b) => take(b, 'Pinned'));
  allBids.filter((b) => isOpen(b) && b.due && daysTo(b.due) <= 30).sort((a, b) => a.due!.localeCompare(b.due!))
    .forEach((b) => { const d = daysTo(b.due!); take(b, d < 0 ? `${-d} days overdue, still open` : d === 0 ? 'Due today' : `Due in ${d} days`); });
  allBids.filter(isOpen).sort((a, b) => b.modified.localeCompare(a.modified))
    .forEach((b) => { const d = daysSince(b.modified); take(b, d === 0 ? 'Changed today' : `Changed ${d} day${d === 1 ? '' : 's'} ago`); });
  return out;
}

/** The bids to offer when adding one to the chat: pinned first, then the most recently changed, then the rest by name. A query matches name or customer anywhere. */
export function rankForPicker(pinned: ReadonlySet<string>, query = ''): { group: string; bid: MockBid }[] {
  const q = query.trim().toLowerCase();
  if (q) {
    const hit = allBids.filter((b) => `${b.name} ${b.customer}`.toLowerCase().includes(q));
    const starts = (b: MockBid) => (b.short.toLowerCase().startsWith(q) ? 0 : 1);
    return hit.sort((a, b) => starts(a) - starts(b) || a.name.localeCompare(b.name)).map((bid) => ({ group: 'Matches', bid }));
  }
  const pins = allBids.filter((b) => pinned.has(b.bid_id));
  const recent = allBids.filter((b) => !pinned.has(b.bid_id) && b.facts > 0).sort((a, b) => b.modified.localeCompare(a.modified)).slice(0, 5);
  const used = new Set([...pins, ...recent].map((b) => b.bid_id));
  const rest = allBids.filter((b) => !used.has(b.bid_id)).sort((a, b) => a.name.localeCompare(b.name));
  return [...pins.map((bid) => ({ group: 'Pinned', bid })), ...recent.map((bid) => ({ group: 'Recent', bid })), ...rest.map((bid) => ({ group: 'All', bid }))];
}
