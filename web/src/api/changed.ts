// What a write touches. A write names the kinds of data it changed; each one is invalidated, so the pages that show it refetch
// and the rest are only marked out of date.
import type { QueryClient } from '@tanstack/react-query';
import { keys } from './queries';

export type Kind = 'facts' | 'conflicts' | 'values' | 'changes' | 'overview' | 'summaries' | 'matrix' | 'widgets' | 'cards';

/** A change to a fact, a conflict, a value or the matrix can show in all of these (a widget goes out of date). */
export const EVERYTHING: readonly Kind[] = ['facts', 'conflicts', 'values', 'changes', 'overview', 'summaries', 'matrix', 'widgets', 'cards'];

export function changed(qc: QueryClient, bid: string, kinds: readonly Kind[] = EVERYTHING): Promise<unknown> {
  return Promise.all([
    ...kinds.map((k) => qc.invalidateQueries({ queryKey: ['bid', bid, k] })),
    ...(kinds.includes('overview') ? [qc.invalidateQueries({ queryKey: keys.overviewLayout(bid) })] : []), // the layout sits beside the overview's counts
    qc.invalidateQueries({ queryKey: keys.bids }),
  ]);
}
