// The Values page's lists: the filters, the grouping by thing, and the words for why another stated value did not win.
import type { EarlierValue, Value } from '../api/types';
import { isOpen } from './conflictsView';
import { dayText } from './dates';

export type ShowFilter = 'all' | 'other' | 'conflict' | 'review';
export const SHOWS: { key: ShowFilter; label: string }[] = [
  { key: 'all', label: 'All values' },
  { key: 'other', label: 'With other stated values' },
  { key: 'conflict', label: 'With an open conflict' },
  { key: 'review', label: 'Needing review' },
];

/** The statuses a person must settle: the documents disagree, or a document read after the team's change is weighed against it. */
const TO_REVIEW = ['needs_review', 'under_review'];

export const showOf = (v: string | null): ShowFilter => SHOWS.find((s) => s.key === v)?.key ?? 'all';

const hasOpenConflict = (v: Value): boolean => !!v.conflict && isOpen(v.conflict);

const passes = (v: Value, show: ShowFilter): boolean =>
  show === 'all' || (show === 'other' && v.other.length > 0) || (show === 'conflict' && hasOpenConflict(v)) || (show === 'review' && TO_REVIEW.includes(v.status));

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

const WHY: Record<string, string> = { open: 'disagrees', placeholder: 'placeholder', superseded: 'replaced', listed: 'also listed', 'several in one document': 'one of several in one document' };

/** Why another stated value did not become the current one, in a word. */
export const whyWords = (why: unknown): string => WHY[String(why)] ?? String(why);

/** An other value that disagrees is worth a second look; the rest are only listed. */
export const worthALook = (why: unknown): boolean => why === 'open';

export const hasOpenValueConflict = hasOpenConflict;

/** Where a value's status leads: a value under review to the team conflict it waits on (DECISIONS 7.5); none otherwise. */
export const reviewLink = (bid: string, v: Pick<Value, 'status' | 'review'>): string | null =>
  v.status === 'under_review' && v.review ? `/bids/${bid}/conflicts?id=${encodeURIComponent(v.review)}` : null;

const SET_BY: Record<string, string> = { ui: 'Set by you', chat: 'Set by the chat' };

/** An earlier value's story in words: who set it and when, why, and the document that retired it.
 * "Set by you on 5 Dec 2026 · The buyer said so · Retired by Addendum 1"; "From the documents" when no one set it. */
export function earlierWords(e: Pick<EarlierValue, 'source' | 'at' | 'reason' | 'retired_by'>): string {
  const by = SET_BY[e.source] ?? 'From the documents';
  const parts = [e.at && SET_BY[e.source] ? `${by} on ${dayText(e.at)}` : by, e.reason, e.retired_by && `Retired by ${e.retired_by}`];
  return parts.filter(Boolean).join(' \u00b7 ');
}

export interface ValueMark { status: 'under_review' | 'several'; label: string; to: string }

/** What a value a summary row cites says now, when a person should look (the Overview's rows were written earlier):
 * "Under review", to the team conflict it waits on, or "Several values", to the value; null for any other value. */
export function valueMark(bid: string, values: Value[] | undefined, key: string): ValueMark | null {
  const v = values?.find((x) => x.key === key);
  const review = v ? reviewLink(bid, v) : null;
  if (review) return { status: 'under_review', label: 'Under review', to: review };
  if (v?.status === 'several') return { status: 'several', label: 'Several values', to: `/bids/${bid}/values?q=${encodeURIComponent(key)}` };
  return null;
}
