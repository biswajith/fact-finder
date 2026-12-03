// The counts beside the nav items of a bid.
import type { Change, Conflict, Value } from '../api/types';
import { canUndo } from './changesView';
import { openCount } from './conflictsView';

/** The changes still in effect: not undone, and not the undo records themselves. */
export const activeChanges = (list: Pick<Change, 'undone' | 'op'>[]): number => list.filter(canUndo).length;

export interface NavCounts { facts?: number; conflicts?: number; values?: number; changes?: number }

/** What each nav item counts, left out while that list is still loading. */
export function navCounts(conflicts?: Conflict[], values?: Value[], changes?: Change[]): NavCounts {
  return { conflicts: conflicts && openCount(conflicts), values: values?.length, changes: changes && activeChanges(changes) };
}
