// What the Overview's cards say in words: the chip, the footer line, and the cards being written (the stream's events folded with
// the chat's own reducer). Nothing here knows about React.
import type { Card } from '../api/types';
import type { Tone } from '../ui/Chip';
import type { ChatEvent } from './chatEvents';
import { applyEvent, startPending, type Pending } from './chatStream';
import { dayText } from './dates';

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

export const foldCardEvents = (events: CardEvent[], from: LiveRuns = {}): LiveRuns => events.reduce(applyCardEvent, from);

const REASONS: Record<string, string> = {
  after_read: 'after a read', added: 'added', accepted: 'suggestion accepted', asked_by_chat: 'asked by the chat', facts_changed: 'the facts changed',
  documents_changed: 'the documents changed', prompt_edited: 'its prompt was edited', by_hand: 'by hand',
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

/** The cards with no answer, which the page writes with one button (never the outline card). */
export const unwritten = (cards: Pick<Card, 'id' | 'state' | 'kind'>[]): string[] =>
  cards.filter((c) => c.kind !== 'mirror' && c.state === 'not written').map((c) => c.id);
