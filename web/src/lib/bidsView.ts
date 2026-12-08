// What the bids list and the bid home show, from what the API gives: no field here that the server does not send.
import type { Bid, BidSummary } from '../api/types';

/** Whether a bid has been read at least once: the same test everywhere (the server leaves `run` empty until then). */
export const isBuilt = (b: Pick<Bid, 'run'>): boolean => b.run !== '';

export type BidState = BidSummary['state'];
export const STATES: { key: BidState; label: string }[] = [{ key: 'documents', label: 'Documents' }, { key: 'reading', label: 'Reading' }, { key: 'ready', label: 'Ready' }];
export const stateLabel = (s: BidState): string => STATES.find((x) => x.key === s)?.label ?? s;

export type Bucket = 'Overdue' | 'This week' | 'This month' | 'Later' | 'No date';
export const BUCKETS: Bucket[] = ['Overdue', 'This week', 'This month', 'Later', 'No date'];

const DAY = 86_400_000;
const ymd = (iso: string): number => Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10)));

/** Whole days from today (the reader's own date) to a stored YYYY-MM-DD: negative once it has passed; null with no date. */
export function daysTo(due: string | null, today: Date = new Date()): number | null {
  if (!due || !/^\d{4}-\d{2}-\d{2}/.test(due)) return null;
  return Math.round((ymd(due) - Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())) / DAY);
}

/** Whole days since an ISO time (never negative). */
export const daysSince = (iso: string, today: Date = new Date()): number => Math.max(0, Math.floor((today.getTime() - new Date(iso).getTime()) / DAY));

export function dueBucket(b: Pick<BidSummary, 'due'>, today: Date = new Date()): Bucket {
  const d = daysTo(b.due, today);
  return d === null ? 'No date' : d < 0 ? 'Overdue' : d <= 7 ? 'This week' : d <= 30 ? 'This month' : 'Later';
}

export type DueTone = 'late' | 'soon' | 'plain' | 'muted';

/** "in 12 days", "Due today", "3 days overdue", or "No due date". */
export function dueText(due: string | null, today: Date = new Date()): { text: string; tone: DueTone } {
  const d = daysTo(due, today);
  if (d === null) return { text: 'No due date', tone: 'muted' };
  if (d < 0) return { text: `${-d} day${d === -1 ? '' : 's'} overdue`, tone: 'late' };
  if (d === 0) return { text: 'Due today', tone: 'soon' };
  return { text: `in ${d} day${d === 1 ? '' : 's'}`, tone: d <= 14 ? 'soon' : 'plain' };
}

/** The line the code wrote about a bid (what it is waiting for), or where its reading is. Empty when there is nothing to say. */
export function bidLine(b: Pick<BidSummary, 'status_line' | 'state' | 'reading'>): string {
  if (b.status_line) return b.status_line;
  return b.state === 'reading' && b.reading ? `Reading document ${b.reading.done} of ${b.reading.of}` : '';
}

/** The due pill of a card: "Due in 12 days", "Due today", "3 days overdue", "No due date". */
export function dueLabel(due: string | null, today: Date = new Date()): { text: string; tone: DueTone } {
  const d = dueText(due, today);
  return d.tone === 'plain' || (d.tone === 'soon' && d.text.startsWith('in ')) ? { ...d, text: `Due ${d.text}` } : d;
}

/** What "Ask about these" does with the ticked bids: the ones to put in the chat (none when it cannot), and a message about what was refused or left out. */
export function askAbout(picked: BidSummary[], max: number): { ids: string[]; notice: string | null } {
  const ready = picked.filter((b) => b.state !== 'reading');
  const reading = picked.filter((b) => b.state === 'reading');
  const names = reading.map((b) => b.name).join(', ');
  if (ready.length > max) return { ids: [], notice: `The chat takes up to ${max} narrative proposals at once, and ${ready.length} are selected. Unselect ${ready.length - max} to continue.` };
  if (ready.length === 0) return { ids: [], notice: `${names} ${reading.length === 1 ? 'is' : 'are'} still being read, so ${reading.length === 1 ? 'it' : 'they'} cannot be added to the chat yet.` };
  return { ids: ready.map((b) => b.bid_id), notice: reading.length ? `${names} ${reading.length === 1 ? 'is' : 'are'} still being read, so ${reading.length === 1 ? 'it was' : 'they were'} left out of the chat.` : null };
}

/** What the home page's "Needs you" shows: pinned first, then bids due within 30 days (or overdue) by date, then the most recently changed. */
export function needsYou(rows: BidSummary[], limit = 6, today: Date = new Date()): { bid: BidSummary; why: string }[] {
  const out: { bid: BidSummary; why: string }[] = [];
  const taken = new Set<string>();
  const take = (bid: BidSummary, why: string) => { if (out.length < limit && !taken.has(bid.bid_id)) { taken.add(bid.bid_id); out.push({ bid, why }); } };
  rows.filter((b) => b.pinned).sort(byName).forEach((b) => take(b, 'Pinned'));
  rows.filter((b) => { const d = daysTo(b.due, today); return d !== null && d <= 30; })
    .sort((a, b) => (a.due ?? '').localeCompare(b.due ?? '') || byName(a, b))
    .forEach((b) => { const d = daysTo(b.due, today) ?? 0; take(b, d < 0 ? `${-d} day${d === -1 ? '' : 's'} overdue` : d === 0 ? 'Due today' : `Due in ${d} day${d === 1 ? '' : 's'}`); });
  [...rows].sort((a, b) => b.modified.localeCompare(a.modified) || byName(a, b))
    .forEach((b) => { const d = daysSince(b.modified, today); take(b, d === 0 ? 'Changed today' : `Changed ${d} day${d === 1 ? '' : 's'} ago`); });
  return out;
}

const byName = (a: BidSummary, b: BidSummary) => a.name.localeCompare(b.name);

export type Sort = 'due' | 'changed' | 'name';
export const SORTS: { key: Sort; label: string }[] = [{ key: 'due', label: 'Due date' }, { key: 'changed', label: 'Last changed' }, { key: 'name', label: 'Name' }];

/** What the list shows: the search, the filters and the sort. All of it lives in the URL query. */
export interface Filters { q: string; status: BidState[]; due: Bucket[]; conflicts: boolean; sort: Sort }

const list = (v: string | null): string[] => (v ? v.split(',').filter(Boolean) : []);

export function parseFilters(p: URLSearchParams): Filters {
  const sort = p.get('sort');
  return {
    q: p.get('q') ?? '',
    status: list(p.get('status')).filter((s): s is BidState => STATES.some((x) => x.key === s)),
    due: list(p.get('due')).filter((d): d is Bucket => (BUCKETS as string[]).includes(d)),
    conflicts: p.get('conf') === '1',
    sort: SORTS.find((s) => s.key === sort)?.key ?? 'due',
  };
}

/** The query that says these filters: what is at its default is left out. */
export function filtersQuery(f: Filters): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q) p.set('q', f.q);
  if (f.status.length) p.set('status', f.status.join(','));
  if (f.due.length) p.set('due', f.due.join(','));
  if (f.conflicts) p.set('conf', '1');
  if (f.sort !== 'due') p.set('sort', f.sort);
  return p;
}

export const isFiltered = (f: Filters): boolean => !!(f.q.trim() || f.status.length || f.due.length || f.conflicts);

/** The saved views: presets of the filters. */
export const VIEWS: { label: string; set: Partial<Omit<Filters, 'q' | 'sort'>> }[] = [
  { label: 'Due this month', set: { due: ['Overdue', 'This week', 'This month'] } },
  { label: 'Open conflicts', set: { conflicts: true } },
  { label: 'Not read yet', set: { status: ['documents', 'reading'] } },
];

const same = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((x) => b.includes(x));
export const isView = (f: Filters, v: (typeof VIEWS)[number]['set']): boolean =>
  !f.q.trim() && same(f.status, v.status ?? []) && same(f.due, v.due ?? []) && f.conflicts === (v.conflicts ?? false);

export function filterBids(rows: BidSummary[], f: Filters, today: Date = new Date()): BidSummary[] {
  const q = f.q.trim().toLowerCase();
  return rows.filter((b) =>
    (!q || `${b.name} ${b.customer}`.toLowerCase().includes(q))
    && (!f.status.length || f.status.includes(b.state))
    && (!f.due.length || f.due.includes(dueBucket(b, today)))
    && (!f.conflicts || (b.open_conflicts ?? 0) > 0));
}

/** The rows in order: by due date (soonest first, no date last), by last change (newest first), or by name. */
export function sortBids(rows: BidSummary[], sort: Sort): BidSummary[] {
  const r = [...rows];
  if (sort === 'name') return r.sort(byName);
  if (sort === 'changed') return r.sort((a, b) => b.modified.localeCompare(a.modified) || byName(a, b));
  return r.sort((a, b) => (a.due && b.due ? a.due.localeCompare(b.due) : a.due ? -1 : b.due ? 1 : 0) || byName(a, b));
}

/** The sorted rows in their due windows (empty windows left out). */
export function groupByDue(rows: BidSummary[], today: Date = new Date()): { label: Bucket; rows: BidSummary[] }[] {
  return BUCKETS.map((label) => ({ label, rows: rows.filter((b) => dueBucket(b, today) === label) })).filter((g) => g.rows.length > 0);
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
