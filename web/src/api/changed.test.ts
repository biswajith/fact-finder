import { QueryClient } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { changed, kindsOf } from './changed';
import type { ChatEvent } from '../lib/chatEvents';

const ALL = ['facts', 'conflicts', 'values', 'changes', 'overview', 'matrix', 'cards', 'outline'];
const what = (...w: string[]): ChatEvent => ({ type: 'changed', what: w });

describe('kindsOf', () => {
  it('a fact change reloads every page and the outline', () => {
    expect(new Set(kindsOf(what('facts', 'conflicts', 'summaries')))).toEqual(new Set(ALL));
  });

  it('an outline change reloads only the outline', () => {
    expect(kindsOf(what('outlines'))).toEqual(['outline']);
  });

  it('a matrix change reloads the matrix and the change log', () => {
    expect(kindsOf(what('matrix'))).toEqual(['matrix', 'changes']);
  });

  it('an Overview change reloads the Overview, its cards and the change log', () => {
    expect(new Set(kindsOf(what('overview', 'widgets', 'changes')))).toEqual(new Set(['overview', 'cards', 'changes']));
  });

  it('a raised conflict reloads what shows conflicts, never the matrix or the cards', () => {
    for (const e of [what('conflicts'), { type: 'conflict', conflict_id: 'c1' } satisfies ChatEvent]) {
      const kinds = kindsOf(e);
      expect(new Set(kinds)).toEqual(new Set(['conflicts', 'facts', 'values', 'changes', 'overview', 'outline']));
      expect(kinds).not.toContain('matrix');
      expect(kinds).not.toContain('cards');
    }
  });

  it('a changed event that names nothing or a kind the page does not know reloads everything', () => {
    for (const e of [{ type: 'changed' } satisfies ChatEvent, what(), what('documents'), what('outlines', 'documents')]) {
      expect(new Set(kindsOf(e))).toEqual(new Set(ALL));
    }
  });

  it('an event that changes nothing reloads nothing', () => {
    expect(kindsOf({ type: 'text', delta: 'x' })).toEqual([]);
    expect(kindsOf({ type: 'tool', name: 'search', label: 'Searched', ok: true })).toEqual([]);
    expect(kindsOf({ type: 'done', message: { id: 'm', role: 'assistant', at: '', text: '' } })).toEqual([]);
  });
});

describe('changed', () => {
  it('invalidates each kind under the bid, the layout with the overview, the bids list and the approvers\' lists', async () => {
    const qc = new QueryClient();
    const spy = vi.spyOn(qc, 'invalidateQueries');
    await changed(qc, 'b', ['outline', 'overview']);
    const keys = spy.mock.calls.map((c) => c[0]?.queryKey);
    expect(keys).toEqual([['bid', 'b', 'outline'], ['bid', 'b', 'overview'], ['bid', 'b', 'overview-layout'], ['bids'], ['company', 'approvals'], ['company', 'cards']]);
    expect(keys).not.toContainEqual(['bid', 'b', 'facts']);
  });
});
