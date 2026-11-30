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
];

export const originLabel = (origin: string): string => ORIGINS.find((o) => o.key === origin)?.label ?? origin;

export type StatusFilter = 'open' | 'resolved' | 'all';
export interface ConflictFilters { origin: string; status: StatusFilter }

/** Open is anything not yet resolved. */
export const isOpen = (c: Pick<Conflict, 'status'>): boolean => c.status !== 'resolved';

export const openCount = (list: Pick<Conflict, 'status'>[]): number => list.filter(isOpen).length;

export function filterConflicts(list: Conflict[], f: ConflictFilters): Conflict[] {
  return list.filter((c) => (f.origin === 'all' || c.origin === f.origin) && (f.status === 'all' || (f.status === 'open') === isOpen(c)));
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
