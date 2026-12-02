// Which pictures and tables a fact's citations lead to (DECISIONS 1.17), worked out from the citations' kinds alone.
import type { Citation } from '../api/types';

export const FOLD_ROWS = 12; // a whole table with more rows than this starts folded

export interface PictureRef { docNo: number; picture: string; lines: string[] }
export interface TableRef { docNo: number; row: string; rows: string[] }

/** The pictures the citations were read from, once each, with the reading lines they cite. */
export function picturesOf(citations: Citation[]): PictureRef[] {
  const out = new Map<string, PictureRef>();
  for (const c of citations) {
    if (!c.picture) continue;
    const key = `${c.doc_no}:${c.picture}`;
    const ref = out.get(key) ?? { docNo: c.doc_no, picture: c.picture, lines: [] };
    if (c.kind === 'reading') ref.lines.push(c.id);
    out.set(key, ref);
  }
  return [...out.values()];
}

/** The tables the citations cite rows of, one per document (by its first cited row), with every cited row. */
export function tablesOf(citations: Citation[]): TableRef[] {
  const out = new Map<number, TableRef>();
  for (const c of citations) {
    if (c.kind !== 'table_row') continue;
    const ref = out.get(c.doc_no) ?? { docNo: c.doc_no, row: c.id, rows: [] };
    ref.rows.push(c.id);
    out.set(c.doc_no, ref);
  }
  return [...out.values()];
}

/** A citation's kind as the tag its line shows; none for plain text. */
export function citeTag(c: Citation): string {
  if (c.kind === 'reading' || c.kind === 'picture') return 'read from a picture';
  return c.kind === 'table_row' ? 'table row' : '';
}

/** A picture kind as words: `logo_or_decoration` gives "logo or decoration". */
export const kindWords = (kind: string): string => kind.replaceAll('_', ' ');

/** Where a unit is, in words: "Page 4" for a numbered page, the heading itself for a Word file (its "pages" are headings). */
export const placeWords = (pageLabel: string): string => (/^[0-9ivxlcdm]+$/i.test(pageLabel) ? `Page ${pageLabel}` : pageLabel);
