// What the Overview draws above its cards: the counts.
import { factsLink, type ViewName } from './factsView';

export interface Tile { label: string; n: number; to: string }

/** The four tiles: open conflicts, and the facts flagged risk, mandatory and unclear in the chosen view. */
export function tilesOf(bid: string, view: ViewName, openConflicts: number, counts: { risk: number; mandatory: number; unclear: number }): Tile[] {
  return [
    { label: 'Open conflicts', n: openConflicts, to: `/bids/${bid}/conflicts` },
    { label: 'Risks', n: counts.risk, to: factsLink(bid, { flag: 'risk', view }) },
    { label: 'Mandatory', n: counts.mandatory, to: factsLink(bid, { flag: 'mandatory', view }) },
    { label: 'Unclear', n: counts.unclear, to: factsLink(bid, { flag: 'unclear', view }) },
  ];
}
