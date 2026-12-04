// What the Overview draws from the summaries: how many rows a card shows, a row as a list, the tables and pictures a card
// cites, the dated rows of the timeline, and the counts.
import type { Exhibit, Section, SummaryRow } from '../api/blobs';
import { factsLink, pagesOf, type ViewName } from './factsView';

/** A card shows this many rows, then "Show N more rows": cards stay near one height and nothing folds away. */
export const ROWS_SHOWN = 4;

/** A row the summary wrote as three or more items joined by "; ", as those items; otherwise null (it is one sentence). */
export function listItems(text: string): string[] | null {
  const items = text.split('; ').map((x) => x.trim()).filter(Boolean);
  if (items.length < 3) return null;
  // a sentence's last item starts "and" and ends the sentence: as a list item it is neither
  const last = items[items.length - 1].replace(/^and\s+/i, '').replace(/\.$/, '');
  return [...items.slice(0, -1), last];
}

/** The tables and pictures a card's rows cite, each once: a table is cited by many rows, and it is shown once a card.
 * A table is named by its document and its table on the page (`p10.t1` of row `p10.t1r1`). */
export function cardExhibits(rows: SummaryRow[]): Exhibit[] {
  const seen = new Map<string, Exhibit>();
  for (const e of rows.flatMap((r) => r.exhibits ?? [])) {
    const key = e.kind === 'table' ? `t${e.doc_no}:${tableOf(e.row)}` : `p${e.doc_no}:${e.picture}`;
    if (!seen.has(key)) seen.set(key, e);
  }
  return [...seen.values()];
}

/** The table a table row is in: `p10.t1r3` is in `p10.t1`. */
export const tableOf = (row: string): string => row.replace(/r\d+$/, '');

/** A table's number on its page: `p2.t7r1` is table 7. */
export const tableNumber = (row: string): string => /\.t(\d+)/.exec(row)?.[1] ?? '';

/** The page a table row is on: `p10.t1r3` is on page 10. */
export const tablePage = (row: string): string => /^p(\d+)/.exec(row)?.[1] ?? '';

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The rows of Key dates that have a day (the others, such as "TBD", are counted, not drawn). */
export const datedRows = (rows: SummaryRow[]): SummaryRow[] => rows.filter((r) => DAY.test(r.row));

/** The first dated row on or after `today` (YYYY-MM-DD): the one the timeline marks Next. -1 when every day has passed. */
export const nextIndex = (rows: SummaryRow[], today: string): number => rows.findIndex((r) => r.row.slice(0, 10) >= today);

/** Today as YYYY-MM-DD in the reader's own time zone. */
export const todayIso = (now = new Date()): string =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;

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
