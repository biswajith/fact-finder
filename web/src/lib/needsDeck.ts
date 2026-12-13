// The cards of the outline page's "Needs you": everything the assistant could not decide alone, in the order it is asked.
import type { Conflict, OutlineItem, OutlinePage } from '../api/types';
import { isOpen } from './conflictsView';
import { conflictLine, optionOf, questionAbout } from './outlineView';
import { numberedTitle, partNumbers } from './outlinePageView';
import type { QuestionOption } from './questionCard';

type Question = OutlinePage['questions'][number];
type OutlineConflict = OutlinePage['conflicts'][number];

/** One card of the deck. Each has a stable `id`, so the deck keeps its place when others are answered elsewhere. */
export type NeedItem =
  | { kind: 'asked'; id: string; text: string }
  | { kind: 'question'; id: string; q: Question }
  | { kind: 'conflict'; id: string; c: OutlineConflict }
  | { kind: 'left'; id: string; item: OutlineItem }
  | { kind: 'notplaced'; id: string; item: OutlineItem };

/** The tag at the top of a card, for each kind (12 characters or fewer). */
export const NEED_TAG: Record<NeedItem['kind'], string> = { asked: 'Asked', question: 'Question', conflict: 'Conflict', left: 'Left out', notplaced: 'Not placed' };

type Source = Pick<OutlinePage, 'questions' | 'conflicts' | 'left_out' | 'not_placed'>;

/** Every open thing in the order it is asked: what the check asked while drafting, the open questions, the open conflicts, the items left out, the items not placed. */
export function needItems(o: Source, asking: { id: string; text: string }[] = []): NeedItem[] {
  return [
    ...asking.map((f): NeedItem => ({ kind: 'asked', id: `asked:${f.id}`, text: f.text })),
    ...o.questions.map((q): NeedItem => ({ kind: 'question', id: `question:${q.finding}`, q })),
    ...o.conflicts.map((c): NeedItem => ({ kind: 'conflict', id: `conflict:${c.id}`, c })),
    ...o.left_out.map((item): NeedItem => ({ kind: 'left', id: `left:${item.label}`, item })),
    ...o.not_placed.map((item): NeedItem => ({ kind: 'notplaced', id: `notplaced:${item.label}`, item })),
  ];
}

/** The lines under a question: what was found, the buyer's words, why it is open. */
export const questionLines = (q: Question): { label: string; text: string }[] => questionAbout(q);

/** The question's own options as the card draws them. */
export const questionOptions = (q: Question): QuestionOption[] => q.options.map(optionOf);

/** The lines under a conflict: the conflict in one line, and the sections it touches. */
export function conflictLines(c: OutlineConflict, parts: { key: string; title: string }[]): { label: string; text: string }[] {
  const numbers = partNumbers(parts);
  const touched = c.parts.map((k) => { const p = parts.find((x) => x.key === k); return p ? numberedTitle(numbers[k] ?? 0, p.title) : k; });
  return [{ label: 'Conflict', text: conflictLine(c, parts) }, ...(touched.length ? [{ label: 'Touches', text: touched.join(', ') }] : [])];
}

/** The lines under an item left out or not placed: its text, and why. */
export const itemLines = (i: Pick<OutlineItem, 'text' | 'reason'>): { label: string; text: string }[] =>
  [{ label: 'Text', text: i.text }, ...(i.reason ? [{ label: 'Why', text: i.reason }] : [])].filter((l) => l.text);

/** What "Put it back" fills the change box with. */
export const putBackText = (label: string): string => `Put ${label} back in the outline: `;

/** What placing an item in a section fills the change box with; `section` is the section as the nav numbers it ("2. Pricing"). */
export const placeText = (label: string, section: string): string => `Place ${label} in section ${section}: `;

/** What "Something else" on an item of the outline fills the change box with. */
export const aboutText = (label: string, words: string): string => `About ${label}: ${words}`;

const SAYS_MAX = 160; // the most of a side's words a row shows; the rest is cut with "…"

/** A side's words in one row, cut at a word near SAYS_MAX. */
export const saysShort = (t: string): string => {
  const one = t.replace(/\s+/g, ' ').trim();
  if (one.length <= SAYS_MAX) return one;
  const cut = one.slice(0, SAYS_MAX);
  return `${cut.slice(0, cut.lastIndexOf(' ') > SAYS_MAX * 0.6 ? cut.lastIndexOf(' ') : SAYS_MAX).trimEnd()}…`;
};

/** Whether an answer is named only by where it is stated (its citation's page and heading), so its own words say what it is. */
export const namedByPlace = (x: Conflict['options'][number]): boolean => Boolean(x.citation && x.text && x.text !== x.label);

/** The answers of a conflict as options: its own list for an open conflict, none when it is settled or not at hand. An answer named only by
 *  where it is stated is named by its words instead (two sides often share a page and heading), with the place and what choosing it changes
 *  under it; an answer named by what it does ("Keep ours") keeps its name. */
export const conflictChoices = (found: Conflict | undefined): QuestionOption[] =>
  (found && isOpen(found) ? found.options.map((x, i) => {
    const own = namedByPlace(x);
    const detail = [own ? x.label : '', x.effect].filter(Boolean).join(' · ');
    return { id: String(i), label: own ? saysShort(x.text) : x.label, detail: detail || undefined };
  }) : []);

/** The question a conflict card asks: the conflict's own, else its title; a conflict of our own records has no title to show. */
export const conflictQuestion = (found: Conflict | undefined, c: Pick<OutlineConflict, 'internal' | 'title'>): string =>
  found?.question || found?.title || (c.internal ? 'How should this open conflict be settled?' : c.title);
