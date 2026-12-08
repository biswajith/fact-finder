import { describe, expect, it } from 'vitest';
import { appendTurn, applyEvent, changesData, currentLine, startPending, type Pending } from './chatStream';
import type { ChatEvent, ChatMessage } from './chatEvents';

const run = (events: ChatEvent[]): Pending => events.reduce(applyEvent, startPending('hello'));

describe('applyEvent', () => {
  it('builds the answer from its text, its tools, its conflicts and its plan', () => {
    const p = run([
      { type: 'tool', name: 'search', label: 'Searched the document', ok: true },
      { type: 'plan', status: 'awaiting_approval', steps: [{ step: 'Look up', done: false }] },
      { type: 'text', delta: 'Shall I ' },
      { type: 'text', delta: 'go ahead?' },
      { type: 'conflict', conflict_id: 'q:f_1' },
    ]);
    expect(p).toMatchObject({ user: 'hello', text: 'Shall I go ahead?', conflictIds: ['q:f_1'], error: '' });
    expect(p.tools).toEqual([{ name: 'search', label: 'Searched the document', ok: true }]);
    expect(p.planning).toEqual({ status: 'awaiting_approval', steps: [{ step: 'Look up', done: false }] });
  });

  it('keeps every progress line in order: each new line ends the one before, and the tool\'s own event ends its lines', () => {
    const lines = run([{ type: 'progress', name: 'outline', text: 'listing the items' }, { type: 'progress', name: 'outline', text: 'placing 142 items' }]);
    expect(lines.progress).toEqual([{ name: 'outline', text: 'listing the items', done: true }, { name: 'outline', text: 'placing 142 items', done: false }]);
    expect(currentLine(lines)).toEqual({ name: 'outline', text: 'placing 142 items', done: false });
    const other = applyEvent(lines, { type: 'tool', name: 'search', label: 'Searched', ok: true });
    expect(currentLine(other)).toEqual(currentLine(lines));
    const ended = applyEvent(lines, { type: 'tool', name: 'outline', label: 'Made the outline', ok: true });
    expect(ended.progress.map((l) => [l.text, l.done])).toEqual([['listing the items', true], ['placing 142 items', true]]);
    expect(currentLine(ended)).toBeNull();
    expect(ended.tools).toEqual([{ name: 'outline', label: 'Made the outline', ok: true }]);
    expect(currentLine(startPending('x'))).toBeNull();
  });

  it('folds the outline tool\'s build events into a draft, and leaves it null for a run that sends none or only unknown kinds', () => {
    expect(run([{ type: 'progress', name: 'outline', text: 'Step 1 of 6: Reading' }]).build).toBeNull();
    expect(run([{ type: 'outline_build', name: 'outline', event: { kind: 'later' } }]).build).toBeNull();
    const p = run([
      { type: 'outline_build', name: 'outline', event: { kind: 'prescribed', titles: ['Pricing'] } as { kind: string } },
      { type: 'outline_build', name: 'outline', event: { kind: 'later' } },
    ]);
    expect(p.build?.prescribed).toEqual(['Pricing']);
    expect(p.progress).toEqual([]);
  });

  it('keeps an error the stored message does not carry, and drops one it does', () => {
    const failed = run([{ type: 'error', message: 'The model is busy' }]);
    expect(failed.error).toBe('The model is busy');
    const stored = applyEvent(failed, { type: 'done', message: { id: 'm', role: 'assistant', at: '', text: 'The model is busy' } });
    expect(stored.error).toBe('');
    const other = applyEvent(failed, { type: 'done', message: { id: 'm', role: 'assistant', at: '', text: 'Something else' } });
    expect(other.error).toBe('The model is busy');
  });

  it('knows which events changed data', () => {
    expect(changesData({ type: 'changed' })).toBe(true);
    expect(changesData({ type: 'conflict', conflict_id: 'c' })).toBe(true);
    expect(changesData({ type: 'text', delta: 'x' })).toBe(false);
  });
});

describe('appendTurn', () => {
  const stored: ChatMessage = { id: 'm_1', role: 'assistant', at: 'then', text: 'Done.' };

  it('adds the question and the stored answer once', () => {
    const out = appendTurn([], startPending('hello'), stored, 'now');
    expect(out.map((m) => [m.role, m.text])).toEqual([['user', 'hello'], ['assistant', 'Done.']]);
  });

  it('keeps what arrived when the stream ended without a final message, and nothing when nothing arrived', () => {
    const arrived = run([{ type: 'text', delta: 'Half an answ' }]);
    expect(appendTurn([], arrived, null, 'now').map((m) => m.text)).toEqual(['hello', 'Half an answ']);
    expect(appendTurn([stored], startPending('hello'), null, 'now')).toEqual([stored]);
  });
});
