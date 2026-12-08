// The Conflicts page's lists: the origins (where a conflict came from), the filters, and a settled conflict's answer in words.
import type { Conflict } from '../api/types';

export const ORIGINS: { key: string; label: string }[] = [
  { key: 'check', label: 'Check' },
  { key: 'xref', label: 'Cross-reference' },
  { key: 'relate', label: 'Relation' },
  { key: 'ladder', label: 'Level' },
  { key: 'pair', label: 'Pair' },
  { key: 'key', label: 'Value' },
  { key: 'consistency', label: 'Consistency' },
  { key: 'raised', label: 'Raised' },
  { key: 'team', label: 'Team correction' },
];

export const originLabel = (origin: string): string => ORIGINS.find((o) => o.key === origin)?.label ?? origin;

export type StatusFilter = 'open' | 'resolved' | 'all';
export interface ConflictFilters { origin: string; status: StatusFilter }

/** Open is anything not yet resolved. */
export const isOpen = (c: Pick<Conflict, 'status'>): boolean => c.status !== 'resolved';

export const openCount = (list: Pick<Conflict, 'status'>[]): number => list.filter(isOpen).length;

/** Reasons shown before every other conflict: a plan that breaks a rule of the buyer's can disqualify the bid. */
const FIRST_REASONS = ['breaks a rule'];
// `reason` is a stored field the API passes through without naming it, so it is read with care.
const reasonOf = (c: Conflict): string => {
  const r: unknown = (c as { reason?: unknown }).reason;
  return typeof r === 'string' ? r : '';
};
const rank = (c: Conflict): number => (FIRST_REASONS.includes(reasonOf(c)) ? 0 : 1);

/** The conflicts the filters keep, rule breaches first; otherwise in the order the server gave. */
export function filterConflicts(list: Conflict[], f: ConflictFilters): Conflict[] {
  const kept = list.filter((c) => (f.origin === 'all' || c.origin === f.origin) && (f.status === 'all' || (f.status === 'open') === isOpen(c)));
  return kept.map((c, i) => [rank(c), i, c] as const).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([, , c]) => c);
}

/** How many conflicts each origin has, among those with this status. */
export function originCounts(list: Conflict[], status: StatusFilter): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const c of filterConflicts(list, { origin: 'all', status })) counts[c.origin] = (counts[c.origin] ?? 0) + 1;
  return counts;
}

/** What the customer chose: the option's label, or their own words. */
export function answerOf(c: Pick<Conflict, 'resolution'>): string {
  const r = c.resolution;
  if (!r) return 'your choice';
  const label = typeof r.label === 'string' ? r.label : '';
  const text = typeof r.text === 'string' ? r.text : '';
  if (r.option === null || r.option === undefined) return text || label || 'your own answer';
  return label || text || 'your choice';
}

/** The words that open a conflict card: what the checker found, or (with nothing found) what this kind of conflict is. */
export const leadOf = (c: Pick<Conflict, 'description' | 'meaning'>): string => c.description || c.meaning || '';
