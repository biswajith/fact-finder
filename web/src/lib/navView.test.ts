import { describe, expect, it } from 'vitest';
import type { Change, Conflict, Value } from '../api/types';
import { activeChanges, navCounts } from './navView';

const change = (op: string, undone = false, undoable = !undone && op !== 'undo') => ({ id: op, op, undone, undoable }) as unknown as Change;

describe('navCounts', () => {
  it('counts open conflicts, values, and the changes still in effect', () => {
    const changes = [change('edit'), change('edit', true), change('undo'), change('delete')];
    expect(activeChanges(changes)).toBe(2);
    const conflicts = [{ status: 'open' }, { status: 'resolved' }] as Conflict[];
    expect(navCounts(conflicts, [{}, {}, {}] as Value[], changes)).toEqual({ conflicts: 1, values: 3, changes: 2 });
  });

  it('follows what the server says can be undone, not the kind of change', () => {
    expect(activeChanges([change('edit', false, false), change('undo', false, true)])).toBe(1);
  });

  it('leaves out a count that is still loading', () => {
    expect(navCounts()).toEqual({ conflicts: undefined, values: undefined, changes: undefined });
  });
});
