// What the Overview's cards say in words: the chip, the footer line, and the cards being written (the stream's events folded with
// the chat's own reducer). Nothing here knows about React.
import type { Card, CardIn, CardPatch } from '../api/types';
import type { Tone } from '../ui/Chip';
import type { ChatEvent } from './chatEvents';
import { applyEvent, startPending, type Pending } from './chatStream';
import { dayText } from './dates';
import { firstLine } from './firstLine';

/** An event of the cards stream: a card's state changed, or one event of a card's run (the chat's own event). */
export type CardEvent =
  | { type: 'card'; card_id: string; state: Card['state']; reason: string }
  | { type: 'event'; card_id: string; run_id: string; event: ChatEvent };

/** A card being written now: which run it is, and what the run has shown so far, as a live chat turn would. */
export interface LiveRun { runId: string; pending: Pending }
export type LiveRuns = Record<string, LiveRun>;

/** One event folded in. A new run of a card starts afresh; a card that is done, failed or waiting again has nothing live to show
 *  (its answer comes with the list). The same events in the same order give the same result, whether replayed or live. */
export function applyCardEvent(runs: LiveRuns, e: CardEvent): LiveRuns {
  if (e.type === 'card') {
    if (e.state === 'running' || !(e.card_id in runs)) return runs;
    return Object.fromEntries(Object.entries(runs).filter(([id]) => id !== e.card_id));
  }
  const run = runs[e.card_id];
  const base = run && run.runId === e.run_id ? run.pending : startPending('');
  return { ...runs, [e.card_id]: { runId: e.run_id, pending: applyEvent(base, e.event) } };
}

const REASONS: Record<string, string> = {
  after_read: 'after a read', added: 'added', accepted: 'suggestion accepted', asked_by_chat: 'asked by the chat', facts_changed: 'the facts changed',
  documents_changed: 'the documents changed', prompt_edited: 'its prompt was edited', by_hand: 'by hand',
  conflict_answered: 'after an answer to a conflict', facts_added: 'new facts were added',
};

/** A reason the runner gives, in words (an unknown one with its underscores taken out). */
export const reasonText = (r: string): string => REASONS[r] ?? r.replaceAll('_', ' ');

/** The card's one status chip, or null when there is nothing to say (written and fresh, or not written yet: the body says it). */
export function chipOf(c: Pick<Card, 'state' | 'why_stale' | 'reason'>): { label: string; tone: Tone; title: string } | null {
  const why = c.reason ? `: ${reasonText(c.reason)}` : '';
  switch (c.state) {
    case 'queued': return { label: 'Waiting', tone: 'neutral', title: `Waiting to be written${why}` };
    case 'running': return { label: 'Writing', tone: 'accent', title: `Being written${why}` };
    case 'stale': return { label: 'Out of date', tone: 'warn', title: c.why_stale.length ? `Changed since it was written: ${c.why_stale.join('; ')}` : 'Its facts, documents or prompt changed after it was written' };
    case 'failed': return { label: 'Failed', tone: 'bad', title: 'The last write failed' };
    default: return null;
  }
}

/** The chip of a card written again after the customer's answer to a conflict (or taking it back): its words and the Conflicts page it
 *  links to; null for any other card. */
export function conflictChip(bid: string, c: Pick<Card, 'written_reason' | 'conflict_id' | 'conflict_title' | 'answer' | 'state'>): { label: string; to: string } | null {
  if (c.written_reason !== 'conflict_answered' || !c.conflict_id || !c.answer || c.state === 'queued' || c.state === 'running') return null;
  const title = c.conflict_title ? `'${c.conflict_title}'` : 'a conflict';
  return { label: `Rewritten after your answer to ${title}`, to: `/bids/${bid}/conflicts?id=${encodeURIComponent(c.conflict_id)}` };
}

/** The footer's parts for a written card, in order: citations, cost, and when and why it was written. Empty for a card with no answer.
 *  The checks ("✓ Checked" or how many lines are unchecked) are drawn beside them. */
export function footParts(c: Pick<Card, 'answer' | 'cited' | 'cost' | 'written_at' | 'written_reason'>): string[] {
  if (!c.answer) return [];
  const parts: string[] = [];
  if (c.cited.length) parts.push(`From ${c.cited.length} ${c.cited.length === 1 ? 'fact' : 'facts'}`);
  if (c.cost > 0) parts.push(c.cost < 0.01 ? '< $0.01' : `$${c.cost.toFixed(2)}`);
  if (c.written_at) parts.push(`Written ${dayText(c.written_at.slice(0, 10))}${c.written_reason ? `, ${reasonText(c.written_reason)}` : ''}`);
  return parts;
}

/** What a card says in the layout editor: its state in a few words. */
export function cardLine(c: Pick<Card, 'state' | 'cited' | 'answer' | 'outline'>): string {
  if (c.outline) return c.outline.state === 'missing' ? 'No outline yet' : `${c.outline.parts.length} parts`;
  if (!c.answer) return c.state === 'queued' || c.state === 'running' ? 'Being written' : 'Not written yet';
  return c.cited.length ? `From ${c.cited.length} ${c.cited.length === 1 ? 'fact' : 'facts'}` : 'Written';
}

/** The one line a closed card shows: the first sentence of its answer, or its state in words when it has none (being written,
 *  waiting, failed, not written). The outline card says what it holds. */
export function closedLine(c: Pick<Card, 'state' | 'cited' | 'answer' | 'outline' | 'error'>): string {
  if (c.outline) return cardLine(c);
  if (c.state === 'running') return 'Writing…';
  const first = c.answer ? firstLine(c.answer) : '';
  if (first) return first;
  if (c.state === 'queued') return 'Waiting to be written…';
  if (c.state === 'failed') return c.error || 'It could not be written.';
  return c.answer ? cardLine(c) : 'Not written yet';
}

/** The cards with no answer, which the page writes with one button (never the outline card). */
export const unwritten = (cards: Pick<Card, 'id' | 'state' | 'kind'>[]): string[] =>
  cards.filter((c) => c.kind !== 'mirror' && c.state === 'not written').map((c) => c.id);

/** What the card dialog shows and offers for one kind of card. A system card keeps its title and runs on the bid's own wording of its
 *  prompt (it can go back to the app's); a card the reader added, or the chat or an accepted suggestion made, is theirs to rename and delete. */
interface DialogShape {
  heading: string; saveLabel: string; titleEditable: boolean; canReset: boolean; canDelete: boolean;
}

/** The card the dialog edits: null for a new card. The outline card has no dialog (it has no prompt). */
type EditedCard = Pick<Card, 'kind' | 'edited'> | null;

export function dialogShape(card: EditedCard): DialogShape {
  if (card === null) return { heading: 'Add a card', saveLabel: 'Add card', titleEditable: true, canReset: false, canDelete: false };
  if (card.kind === 'system') return { heading: 'Edit card', saveLabel: 'Save and write again', titleEditable: false, canReset: card.edited, canDelete: false };
  return { heading: 'Edit card', saveLabel: 'Save and write again', titleEditable: true, canReset: false, canDelete: true };
}


interface CardForm { title: string; prompt: string }

/** What the dialog starts with: the card's title and prompt, or nothing for a new card. */
export const startForm = (c: Pick<Card, 'title' | 'prompt'> | null): CardForm => ({ title: c?.title ?? '', prompt: c?.prompt ?? '' });

/** The body of `POST /cards` for a new card: both words, as typed with the ends trimmed. */
export const newBody = (f: CardForm): CardIn => ({ title: f.title.trim(), prompt: f.prompt.trim() });

/** The body of `PATCH /cards/{id}`: only what changed (a system card never sends its title), or null when nothing did. */
export function patchBody(c: Pick<Card, 'kind' | 'title' | 'prompt'>, f: CardForm): CardPatch | null {
  const body: CardPatch = {};
  if (c.kind !== 'system' && f.title.trim() !== c.title) body.title = f.title.trim();
  if (f.prompt.trim() !== c.prompt.trim()) body.prompt = f.prompt.trim();
  return body.title === undefined && body.prompt === undefined ? null : body;
}

/** What stops the dialog from saving, in words; empty when it can save. A card with no change cannot be saved either. */
export function formProblem(shape: DialogShape, f: CardForm, changed: boolean): string {
  if (shape.titleEditable && !f.title.trim()) return 'Give the card a title.';
  if (!f.prompt.trim()) return 'Say what the card should write.';
  return changed ? '' : 'Nothing has changed.';
}
