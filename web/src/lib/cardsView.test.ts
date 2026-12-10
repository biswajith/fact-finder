import { describe, expect, it } from 'vitest';
import type { Card } from '../api/types';
import type { ChatEvent } from './chatEvents';
import { applyEvent, startPending } from './chatStream';
import { applyCardEvent, cardLine, chipOf, closedLine, conflictChip, dialogShape, footParts, formProblem, newBody, patchBody, reasonText, startForm, unwritten, type CardEvent } from './cardsView';

const ev = (card_id: string, run_id: string, event: ChatEvent): CardEvent => ({ type: 'event', card_id, run_id, event });
const RUN: CardEvent[] = [
  { type: 'card', card_id: 'buyer', state: 'running', reason: 'after_read' },
  ev('buyer', 'r1', { type: 'progress', name: 'search', text: 'looking' }),
  ev('buyer', 'r1', { type: 'tool', name: 'search', label: 'Searched', ok: true }),
  ev('dates', 'r2', { type: 'text', delta: 'Dates: ' }),
  ev('buyer', 'r1', { type: 'text', delta: 'The buyer ' }),
  ev('buyer', 'r1', { type: 'text', delta: 'is a council.' }),
];

const card = (over: Partial<Card> = {}): Card => ({
  id: 'buyer', title: 'Buyer', kind: 'system', version: 1, prompt: 'p', edited: false, state: 'done', why_stale: [], answer: 'a', cited: ['f1', 'f2'],
  unchecked: [], cost: 0.0123, written_at: '2026-12-01T10:00:00Z', written_reason: 'after_read', reason: '', error: '', conflict_id: '', conflict_title: '', ...over,
});

describe('a card being written', () => {
  it('folds a run exactly as a live chat turn folds it', () => {
    const chat = [RUN[1], RUN[2], RUN[4], RUN[5]].reduce((p, e) => (e.type === 'event' ? applyEvent(p, e.event) : p), startPending(''));
    const live = RUN.reduce(applyCardEvent, {}).buyer.pending;
    expect(live).toEqual(chat);
    expect(live.text).toBe('The buyer is a council.');
    expect(live.tools).toEqual([{ name: 'search', label: 'Searched', ok: true }]);
  });

  it('gives the same result for a replayed buffer then live events as for all the events at once', () => {
    for (let k = 0; k <= RUN.length; k++) {
      expect(RUN.slice(k).reduce(applyCardEvent, RUN.slice(0, k).reduce(applyCardEvent, {}))).toEqual(RUN.reduce(applyCardEvent, {}));
    }
  });

  it('keeps each card\'s run apart, and starts afresh for a new run of a card', () => {
    const runs = RUN.reduce(applyCardEvent, {});
    expect(runs.dates.pending.text).toBe('Dates: ');
    const again = applyCardEvent(runs, ev('buyer', 'r9', { type: 'text', delta: 'New' }));
    expect(again.buyer.pending.text).toBe('New');
    expect(again.buyer.pending.tools).toEqual([]);
  });

  it('drops a card that is done, failed or waiting again, and ignores a state for a card it does not hold', () => {
    const runs = RUN.reduce(applyCardEvent, {});
    expect(Object.keys(applyCardEvent(runs, { type: 'card', card_id: 'buyer', state: 'done', reason: '' }))).toEqual(['dates']);
    expect(applyCardEvent(runs, { type: 'card', card_id: 'buyer', state: 'running', reason: '' })).toBe(runs);
    expect(applyCardEvent(runs, { type: 'card', card_id: 'zzz', state: 'failed', reason: '' })).toBe(runs);
  });
});

describe('what a card says', () => {
  it('has one chip for each state that needs one', () => {
    expect(chipOf(card())).toBeNull();
    expect(chipOf(card({ state: 'not written' }))).toBeNull();
    expect(chipOf(card({ state: 'running', reason: 'by_hand' }))?.label).toBe('Writing');
    expect(chipOf(card({ state: 'queued' }))?.label).toBe('Waiting');
    expect(chipOf(card({ state: 'failed' }))?.tone).toBe('bad');
    const stale = chipOf(card({ state: 'stale', why_stale: ['a fact changed'] }));
    expect(stale?.label).toBe('Out of date');
    expect(stale?.title).toContain('a fact changed');
  });

  it('says where a written card comes from in the footer, and nothing for one with no answer', () => {
    expect(footParts(card())).toEqual(['From 2 facts', '$0.01', 'Written 1 Dec 2026, after a read']);
    expect(footParts(card({ cited: ['f1'], cost: 0.002, written_reason: '' }))).toEqual(['From 1 fact', '< $0.01', 'Written 1 Dec 2026']);
    expect(footParts(card({ answer: '' }))).toEqual([]);
    expect(reasonText('some_new_reason')).toBe('some new reason');
  });

  it('lists the unwritten cards (never the outline) and describes a card in a line', () => {
    expect(unwritten([card({ id: 'a', state: 'not written' }), card({ id: 'b' }), card({ id: 'outline', kind: 'mirror', state: 'not written' })])).toEqual(['a']);
    expect(cardLine(card({ answer: '', state: 'not written' }))).toBe('Not written yet');
    expect(cardLine(card({ answer: '', state: 'running' }))).toBe('Being written');
    expect(cardLine(card())).toBe('From 2 facts');
  });

  it('says one line for a closed card: its first sentence, or its state', () => {
    expect(closedLine(card({ answer: 'Three gates apply. More follow.' }))).toBe('Three gates apply.');
    expect(closedLine(card({ answer: 'Old text.', state: 'running' }))).toBe('Writing…');
    expect(closedLine(card({ answer: '', state: 'queued' }))).toBe('Waiting to be written…');
    expect(closedLine(card({ answer: '', state: 'failed', error: 'No key' }))).toBe('No key');
    expect(closedLine(card({ answer: '', state: 'not written' }))).toBe('Not written yet');
    expect(closedLine(card({ answer: '[[table:b/t_0123456789]]' }))).toBe('From 2 facts');
  });
});

describe('the card dialog', () => {
  const added = { kind: 'reader' as const, edited: false };

  it('keeps a system card\'s title fixed and offers going back only when the bid has its own wording', () => {
    expect(dialogShape({ kind: 'system', edited: false })).toMatchObject({ titleEditable: false, canReset: false, canDelete: false });
    expect(dialogShape({ kind: 'system', edited: true })).toMatchObject({ titleEditable: false, canReset: true, canDelete: false });
  });

  it('lets an added card be renamed and deleted, and a new card be typed in full', () => {
    expect(dialogShape(added)).toMatchObject({ titleEditable: true, canReset: false, canDelete: true });
    expect(dialogShape(null)).toMatchObject({ heading: 'Add a card', saveLabel: 'Add card', titleEditable: true, canReset: false, canDelete: false });
  });


  it('starts from the card\'s words, or empty', () => {
    expect(startForm(card({ title: 'Buyer', prompt: 'Say who buys.' }))).toEqual({ title: 'Buyer', prompt: 'Say who buys.' });
    expect(startForm(null)).toEqual({ title: '', prompt: '' });
  });

  it('builds a new card\'s body with the ends trimmed', () => {
    expect(newBody({ title: ' Risks ', prompt: ' List them.\n' })).toEqual({ title: 'Risks', prompt: 'List them.' });
  });

  it('patches a system card with its prompt only, and nothing when the prompt is as it was', () => {
    const c = card({ prompt: 'Say who buys.' });
    expect(patchBody(c, { title: 'Other', prompt: 'Say who pays.' })).toEqual({ prompt: 'Say who pays.' });
    expect(patchBody(c, { title: 'Buyer', prompt: 'Say who buys.  ' })).toBeNull();
  });

  it('patches an added card with only what changed', () => {
    const c = card({ kind: 'reader', title: 'Risks', prompt: 'List them.' });
    expect(patchBody(c, { title: 'Top risks', prompt: 'List them.' })).toEqual({ title: 'Top risks' });
    expect(patchBody(c, { title: 'Risks', prompt: 'List the top 3.' })).toEqual({ prompt: 'List the top 3.' });
    expect(patchBody(c, { title: 'Top risks', prompt: 'List the top 3.' })).toEqual({ title: 'Top risks', prompt: 'List the top 3.' });
  });

  it('says what stops a save', () => {
    const added = dialogShape({ kind: 'reader', edited: false });
    const system = dialogShape({ kind: 'system', edited: false });
    expect(formProblem(added, { title: ' ', prompt: 'x' }, true)).toBe('Give the card a title.');
    expect(formProblem(system, { title: '', prompt: 'x' }, true)).toBe('');
    expect(formProblem(system, { title: '', prompt: ' ' }, true)).toBe('Say what the card should write.');
    expect(formProblem(system, { title: '', prompt: 'x' }, false)).toBe('Nothing has changed.');
  });
});

describe('a card written after an answer to a conflict', () => {
  const after = { written_reason: 'conflict_answered', conflict_id: 'k:1', conflict_title: 'Two due dates' };

  it('has a chip with the conflict\'s title that links to it on the Conflicts page', () => {
    expect(conflictChip('b1', card(after))).toEqual({ label: "Rewritten after your answer to 'Two due dates'", to: '/bids/b1/conflicts?id=k%3A1' });
    expect(conflictChip('b1', card({ ...after, conflict_title: '' }))?.label).toBe('Rewritten after your answer to a conflict');
    expect(conflictChip('b1', card({ ...after, state: 'stale' }))).not.toBeNull();
  });

  it('has none for another reason, with no answer, or while the card is being written again', () => {
    expect(conflictChip('b1', card())).toBeNull();
    expect(conflictChip('b1', card({ ...after, answer: '' }))).toBeNull();
    expect(conflictChip('b1', card({ ...after, state: 'running' }))).toBeNull();
    expect(conflictChip('b1', card({ ...after, conflict_id: '' }))).toBeNull();
  });

  it('says why the card was written in the footer', () => {
    expect(reasonText('conflict_answered')).toBe('after an answer to a conflict');
    expect(reasonText('facts_added')).toBe('new facts were added');
  });
});
