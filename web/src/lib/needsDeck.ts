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

/** The answers of a conflict as options, each with what it changes: its own list for an open conflict, none when it is settled or not at hand. */
export const conflictChoices = (found: Conflict | undefined): QuestionOption[] =>
  (found && isOpen(found) ? found.options.map((x, i) => ({ id: String(i), label: x.label, detail: x.effect || undefined })) : []);

/** The question a conflict card asks: the conflict's own, else its title; a conflict of our own records has no title to show. */
export const conflictQuestion = (found: Conflict | undefined, c: Pick<OutlineConflict, 'internal' | 'title'>): string =>
  found?.question || found?.title || (c.internal ? 'How should this open conflict be settled?' : c.title);
