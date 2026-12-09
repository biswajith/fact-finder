// The Conflicts page's lists: the origins (where a conflict came from), the filters, and a settled conflict's answer in words.
import type { Conflict } from '../api/types';
import type { ConflictChoice } from './chatEvents';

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

// The ask card: which answers can be picked together, and what the Answer button does.

type Clash = Conflict['clashes'][number];

/** The server's clash between two options, whichever order they are given in; undefined when they do not clash. */
export function clashBetween(c: Pick<Conflict, 'clashes'>, i: number, j: number): Clash | undefined {
  const [a, b] = i < j ? [i, j] : [j, i];
  return c.clashes.find((x) => x.a === a && x.b === b);
}

/** The picks after a click on option `i`: one that stands alone ("Ask the buyer") clears the rest, and any other pick clears it. */
export function togglePick(c: Pick<Conflict, 'exclusive'>, picks: number[], i: number): number[] {
  if (picks.includes(i)) return picks.filter((p) => p !== i);
  if (c.exclusive.includes(i)) return [i];
  return [...picks.filter((p) => !c.exclusive.includes(p)), i].sort((a, b) => a - b);
}

/** The sentence for a toggle that is off: what picking it now would clash with (a pick made without clearing another), or ''. */
export function wouldClash(c: Pick<Conflict, 'clashes' | 'options' | 'exclusive'>, picks: number[], i: number): string {
  if (picks.includes(i) || c.exclusive.includes(i)) return '';
  const hit = picks.filter((p) => !c.exclusive.includes(p)).map((p) => clashBetween(c, p, i)).find((x) => x !== undefined);
  return hit ? `${c.options[hit.a]?.label ?? ''} and ${c.options[hit.b]?.label ?? ''}: ${hit.reason}` : '';
}

/** The clashes among the picks made; nothing is recorded while there is one. */
export const pickClashes = (c: Pick<Conflict, 'clashes'>, picks: number[]): Clash[] => c.clashes.filter((x) => picks.includes(x.a) && picks.includes(x.b));

export function clashSentence(c: Pick<Conflict, 'clashes' | 'options'>, picks: number[]): string {
  return pickClashes(c, picks).map((x) => `${c.options[x.a]?.label ?? ''} and ${c.options[x.b]?.label ?? ''}: ${x.reason}`).join(' ');
}

export interface AnswerState {
  /** Answer can be pressed: something is picked or written, and the picks do not clash. */
  canAnswer: boolean;
  /** The picks clash: the card says why, records nothing, and offers to talk it through in the chat. */
  talkItThrough: boolean;
  clash: string;
}

export function answerState(c: Pick<Conflict, 'clashes' | 'options'>, picks: number[], own: string): AnswerState {
  const clash = clashSentence(c, picks);
  return { canAnswer: (picks.length > 0 || own.trim() !== '') && clash === '', talkItThrough: clash !== '', clash };
}

/** "Asked the buyer" on a conflict that was asked and is still open; else ''. */
export const askedTag = (c: Pick<Conflict, 'asked' | 'status'>): string => (c.asked && isOpen(c) ? 'Asked the buyer' : '');

const listed = (labels: string[]): string => (labels.length < 2 ? labels.join('') : `${labels.slice(0, -1).join(', ')} and ${labels[labels.length - 1]}`);

/** What the customer says to the chat when picks clash and they want to talk it through (written by code, never by a model). */
export function talkMessage(c: Pick<Conflict, 'title' | 'clashes' | 'options'>, picks: number[], own: string): string {
  const picked = listed(picks.map((p) => `"${c.options[p]?.label ?? ''}"`));
  const why = pickClashes(c, picks).map((x) => x.reason).join(' ');
  const words = own.trim() ? ` My own words: "${own.trim()}".` : '';
  return `I picked ${picked} on "${c.title}"; they clash: ${why}${words} What should I do?`;
}

/** The picks sent with that message, so the server need not read them from the words. */
export const talkChoice = (c: Pick<Conflict, 'id'>, picks: number[], own: string): ConflictChoice => ({ conflict_id: c.id, options: picks, text: own.trim() || null });
