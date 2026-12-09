// What the Facts page shows and links to: the filters (kept in the URL, so a filtered list can be linked), the query that
// asks the server for them, and the small wording helpers a fact row and a citation share.
import type { Citation, Fact, FactDocument, FactItem } from '../api/types';
import { CATEGORY_NAMES } from './categories';

export const categoryName = (code: string): string => CATEGORY_NAMES[code] ?? code;

/** One-word names for the category toggles. */
export const SHORT: Record<string, string> = {
  B: 'Buyer', C: 'Contract', G: 'Go/no-go', X: 'Disqualifier', D: 'Dates', S: 'Submission', E: 'Evaluation', R: 'Requirements',
  Q: 'Contradiction', PRIORITY: 'Priority', DECIDER: 'Decider', BUDGET: 'Budget', QUESTION: 'Question', COMPETITOR: 'Competitor', ACTION: 'Action',
};

export const FLAGS = ['mandatory', 'risk', 'desirable', 'unclear', 'post-award', 'example'] as const;
export const VIEWS = ['All', 'Bid', 'After award'] as const;
export type ViewName = (typeof VIEWS)[number];

export const viewLabel = (v: ViewName): string => (v === 'All' ? 'All facts' : v === 'Bid' ? 'Bid facts' : 'After award');

export interface FactFilters { q: string; cats: string[]; view: ViewName; flag: string; doc: string; showReplaced: boolean }

export function parseFilters(p: URLSearchParams): FactFilters {
  const view = p.get('view') ?? '';
  return {
    q: p.get('q') ?? '',
    cats: (p.get('cats') ?? '').split(',').filter(Boolean),
    view: (VIEWS as readonly string[]).includes(view) ? (view as ViewName) : 'All',
    flag: p.get('flag') ?? '',
    doc: p.get('doc') ?? '',
    showReplaced: p.get('replaced') === 'show',
  };
}

/** Whether any filter narrows the list (the replaced facts being hidden is the default, not a filter). */
export const isFiltered = (f: FactFilters): boolean => f.cats.length > 0 || f.q !== '' || f.flag !== '' || f.doc !== '' || f.view !== 'All';

/** The query string the server's list and CSV take for these filters; `limit` is for the list only. */
export function serverQuery(f: FactFilters, limit?: number): string {
  const s = new URLSearchParams();
  if (f.q.trim()) s.set('q', f.q.trim());
  if (f.cats.length) s.set('categories', f.cats.join(','));
  if (f.flag) s.set('flags', f.flag);
  if (f.doc) s.set('docs', f.doc);
  if (f.view !== 'All') s.set('view', f.view);
  if (limit !== undefined) s.set('limit', String(limit));
  return s.toString();
}

/** The current query with some keys changed; an empty or undefined value removes a key. */
export function withParams(query: URLSearchParams, change: Record<string, string | undefined>): URLSearchParams {
  const out = new URLSearchParams(query);
  for (const [k, v] of Object.entries(change)) {
    if (v) out.set(k, v);
    else out.delete(k);
  }
  return out;
}

/** A path with a query string; nothing is added when the query is empty. */
export const linkTo = (path: string, query: URLSearchParams): string => (query.size ? `${path}?${query}` : path);

/** The Facts page filtered, as the Overview and Values link to it. */
export function factsLink(bid: string, filters: { cats?: string[]; flag?: string; view?: ViewName; fact?: string }): string {
  const q = withParams(new URLSearchParams(), {
    cats: filters.cats?.join(','), flag: filters.flag, view: filters.view === 'All' ? undefined : filters.view, fact: filters.fact,
  });
  return linkTo(`/bids/${bid}/facts`, q);
}

export const isReplaced = (f: Pick<Fact, 'flags'>): boolean => f.flags.includes('replaced');

/** The items without their replaced facts; an item left with none is dropped. */
export function withoutReplaced(items: FactItem[]): FactItem[] {
  return items.map((it) => ({ ...it, facts: it.facts.filter((f) => !isReplaced(f)) })).filter((it) => it.facts.length > 0);
}

export const countFacts = (items: FactItem[]): number => items.reduce((n, it) => n + it.facts.length, 0);

/** The count line: while more pages remain, say how many of the server's total are shown. */
export function countText(shown: number, total: number, more: boolean, filtered: boolean): string {
  const noun = total === 1 ? 'fact' : 'facts';
  const tail = filtered ? ' match' : '';
  return more ? `Showing ${shown} of ${total} ${noun}${tail ? ' that match' : ''}.` : `${shown} ${shown === 1 ? 'fact' : 'facts'}${tail}.`;
}

/** Page numbers as the summaries give them ("1; 8"): a document without pages (a call, notes) has page 0, which is left out. */
export const pagesOf = (pages: string): string => pages.split(';').map((p) => p.trim()).filter((p) => p && p !== '0').join('; ');

/** "page 8", or nothing for a document that has no pages: the server labels those "0". */
export function pageText(c: Pick<Citation, 'page' | 'page_label'> | undefined): string {
  if (!c || !c.page || c.page_label === '0') return '';
  return `page ${c.page_label || c.page}`;
}

/** Document number to its short label ("RFP", "Call 24 Jul"). */
export const docLabels = (docs: Pick<FactDocument, 'no' | 'label'>[]): Map<number, string> => new Map(docs.map((d) => [d.no, d.label]));

export const labelOf = (labels: Map<number, string>, no: number): string => labels.get(no) || `Document ${no}`;

/** A citation's short name on a chip: the document label and the unit ID ("RFP p7.6", the key of DECISIONS 4.3, not the printed page); else the label and the page; else nothing. */
export function unitLabel(c: Pick<Citation, 'doc_no' | 'id' | 'page' | 'page_label'> | undefined, labels: Map<number, string>): string | null {
  if (!c) return null;
  const label = labelOf(labels, c.doc_no);
  if (c.id) return `${label} ${c.id}`;
  const page = pageText(c);
  return page ? `${label} ${page}` : null;
}

/** What a fact's cite chip says: the document and unit ID; else the category and the page; "fact" while the fact is not loaded. */
export function chipLabel(f: Pick<Fact, 'category' | 'citations'> | undefined, labels: Map<number, string>): string {
  if (!f) return 'fact';
  return unitLabel(f.citations[0], labels) ?? [SHORT[f.category] ?? f.category, pageText(f.citations[0])].filter(Boolean).join(' · ');
}

export interface PageChoice { key: string; docNo: number; page: number; name: string }

/** The pages a fact cites in documents that have a PDF, once each. */
export function pageChoices(citations: Citation[], pdfs: Set<number>, labels: Map<number, string>): PageChoice[] {
  const seen = new Map<string, PageChoice>();
  for (const c of citations) {
    if (!c.page || !pdfs.has(c.doc_no)) continue;
    const key = `${c.doc_no}:${c.page}`;
    if (!seen.has(key)) seen.set(key, { key, docNo: c.doc_no, page: c.page, name: `${labelOf(labels, c.doc_no)}, page ${c.page_label || c.page}` });
  }
  return [...seen.values()];
}
