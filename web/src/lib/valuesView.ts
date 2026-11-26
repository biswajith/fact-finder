// The Values page's lists: the filters, the grouping by thing, and the words for why another stated value did not win.
import type { Value } from '../api/types';

export type ShowFilter = 'all' | 'other' | 'conflict' | 'review';
export const SHOWS: { key: ShowFilter; label: string }[] = [
  { key: 'all', label: 'All values' },
  { key: 'other', label: 'With other stated values' },
  { key: 'conflict', label: 'With an open conflict' },
  { key: 'review', label: 'Needing review' },
];

export const showOf = (v: string | null): ShowFilter => SHOWS.find((s) => s.key === v)?.key ?? 'all';

const hasOpenConflict = (v: Value): boolean => v.conflict !== null && v.conflict !== undefined && v.conflict.status !== 'resolved';

const passes = (v: Value, show: ShowFilter): boolean =>
  show === 'all' || (show === 'other' && v.other.length > 0) || (show === 'conflict' && hasOpenConflict(v)) || (show === 'review' && v.status === 'needs_review');

/** Values whose thing, attribute, value or key has the words searched for (the key is how the buyer's own name for it is found). */
export function filterValues(values: Value[], query: string, show: ShowFilter): Value[] {
  const q = query.trim().toLowerCase();
  return values.filter((v) => (!q || `${v.thing} ${v.attribute} ${v.value} ${v.key}`.toLowerCase().includes(q)) && passes(v, show));
}

/** The values under the thing they are about, in the order the things first appear. */
export function groupByThing(values: Value[]): [string, Value[]][] {
  const by = new Map<string, Value[]>();
  for (const v of values) by.set(v.thing, [...(by.get(v.thing) ?? []), v]);
  return [...by.entries()];
}

const WHY: Record<string, string> = { open: 'disagrees', placeholder: 'placeholder', superseded: 'replaced', listed: 'also listed' };

/** Why another stated value did not become the current one, in a word. */
export const whyWords = (why: unknown): string => WHY[String(why)] ?? String(why);

/** An other value that disagrees is worth a second look; the rest are only listed. */
export const worthALook = (why: unknown): boolean => why === 'open';

export const hasOpenValueConflict = hasOpenConflict;
