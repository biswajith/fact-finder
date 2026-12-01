// What the Overview draws from the summaries: which cards start open, the dated rows of the timeline, and the tiles.
import type { Section, SummaryRow } from '../api/blobs';
import { factsLink, pagesOf, type ViewName } from './factsView';

/** Key dates, Submission and Go/no-go start open; the rest start folded. */
export const OPEN_BY_DEFAULT = ['dates', 'submission', 'gates'];

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The rows of Key dates that have a day (the others, such as "TBD", are counted, not drawn). */
export const datedRows = (rows: SummaryRow[]): SummaryRow[] => rows.filter((r) => DAY.test(r.row));

/** "10 May 2024" from a day; the day is read as it is written, whatever the reader's time zone. */
export const dayWords = (day: string): string =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

/** Whether any section is out of date or empty: something Update summaries would write. */
export const needsWriting = (sections: Section[]): boolean => sections.some((s) => s.stale || s.rows.length === 0);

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

/** The link under a card: the facts of its categories, in the chosen view. */
export const showFactsLink = (bid: string, s: Pick<Section, 'codes'>, view: ViewName): string => factsLink(bid, { cats: s.codes, view });

export interface Sources { shown: string; more: number; all: string }

/** Where a row comes from, short enough for one line: the first two places (a bare number is a page), then how many more. All of them go in a tooltip. */
export function sourcesOf(pages: string, keep = 2): Sources {
  const all = pagesOf(pages).split(';').map((p) => p.trim()).filter(Boolean).map((p) => (/^\d+$/.test(p) ? `p. ${p}` : p));
  return { shown: all.slice(0, keep).join('; '), more: Math.max(0, all.length - keep), all: all.join('; ') };
}
