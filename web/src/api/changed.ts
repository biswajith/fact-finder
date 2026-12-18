// What a write touches. A write names the kinds of data it changed; each one is invalidated, so the pages that show it refetch
// and the rest are only marked out of date.
import type { QueryClient } from '@tanstack/react-query';
import { companyKeys } from './companyQueries';
import { keys } from './queries';
import type { ChatEvent } from '../lib/chatEvents';

export type Kind = 'facts' | 'conflicts' | 'values' | 'changes' | 'overview' | 'matrix' | 'cards' | 'outline';

/** A change to a fact, a conflict, a value or the matrix can show in all of these (a card goes out of date). */
const EVERYTHING: readonly Kind[] = ['facts', 'conflicts', 'values', 'changes', 'overview', 'matrix', 'cards'];

/** What each kind a chat tool names in its `changed` event (chat/tools.py: _FACTS, _OUTLINES, _MATRIX, _OVERVIEW) shows in. */
const SHOWN_IN: Record<string, readonly Kind[]> = {
  facts: [...EVERYTHING, 'outline'], // every page; the outline's `stale`
  conflicts: ['conflicts', 'facts', 'values', 'changes', 'overview', 'outline'], // marks, value status, the log, Needs your answer, the outline's open conflicts
  summaries: ['cards'],
  outlines: ['outline'],
  matrix: ['matrix', 'changes'],
  overview: ['overview'],
  widgets: ['cards'],
  changes: ['changes'],
};

/** The kinds of data a stream event changed: none for an event that changes nothing; everything for a `changed` event that names
 *  nothing or a kind this page does not know (an older or newer server), so a page is never left stale. */
export function kindsOf(e: ChatEvent): readonly Kind[] {
  if (e.type === 'conflict') return SHOWN_IN.conflicts;
  if (e.type !== 'changed') return [];
  const what = e.what ?? [];
  if (!what.length || what.some((w) => !(w in SHOWN_IN))) return [...EVERYTHING, 'outline'];
  return [...new Set(what.flatMap((w) => SHOWN_IN[w]))];
}

export function changed(qc: QueryClient, bid: string, kinds: readonly Kind[] = EVERYTHING): Promise<unknown> {
  return Promise.all([
    ...kinds.map((k) => qc.invalidateQueries({ queryKey: ['bid', bid, k] })),
    ...(kinds.includes('overview') ? [qc.invalidateQueries({ queryKey: keys.overviewLayout(bid) })] : []), // the layout sits beside the overview's counts
    qc.invalidateQueries({ queryKey: keys.bids }),
    qc.invalidateQueries({ queryKey: companyKeys.approvals }), // the exceptions a role has to approve, across bids
    qc.invalidateQueries({ queryKey: companyKeys.cards }), // the cards of each company rule, across bids
  ]);
}
