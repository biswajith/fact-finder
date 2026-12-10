import { facts, type Citation, type Fact, type FactItem } from './durham';

// The design reference keeps its own words for the categories (the app reads them from the server).
export const CATEGORY_NAMES: Record<string, string> = {
  B: 'Buyer information',
  C: 'Contract details',
  G: 'Go/no-go gate',
  X: 'Disqualification criterion',
  D: 'Date',
  S: 'Submission delivery',
  E: 'Evaluation criterion',
  R: 'Requirement',
  Q: 'Contradiction',
  PRIORITY: 'Buyer priority',
  DECIDER: 'Decision maker',
  BUDGET: 'Budget',
  QUESTION: 'Open question',
  COMPETITOR: 'Competitor',
  ACTION: 'Action for our team',
};

export const categoryName = (code: string) => CATEGORY_NAMES[code] ?? code;

export const SHORT: Record<string, string> = {
  B: 'Buyer', C: 'Contract', G: 'Go/no-go', X: 'Disqualifier', D: 'Dates', S: 'Submission', E: 'Evaluation', R: 'Requirements',
  Q: 'Contradiction', PRIORITY: 'Priority', DECIDER: 'Decider', BUDGET: 'Budget', QUESTION: 'Question', COMPETITOR: 'Competitor', ACTION: 'Action',
};

export const VIEWS = ['All', 'Bid', 'After award'] as const;
export type ViewName = (typeof VIEWS)[number];

export interface Filters { q: string; cats: string[]; view: ViewName; flag: string; doc: string; hideReplaced: boolean }

/** The server's own rule for the Bid view: post-award facts are hidden unless they are risky or carry an amount. */
const inView = (f: Fact, view: ViewName) => (view === 'All' ? true : view === 'Bid' ? !f.post_award || f.affects_bid : f.post_award);

export const passes = (f: Fact, x: Filters) =>
  !f.deleted
  && (x.cats.length === 0 || x.cats.includes(f.category))
  && inView(f, x.view)
  && (!x.flag || f.flags.includes(x.flag))
  && (!x.doc || String(f.doc_no) === x.doc)
  && (!x.hideReplaced || !f.flags.includes('replaced'))
  && (!x.q || `${f.text} ${f.key ?? ''}`.toLowerCase().includes(x.q.toLowerCase()));

/** Items with only the facts that pass; an item with none left is dropped. */
export function filterItems(x: Filters): FactItem[] {
  return facts.items
    .map((it) => ({ ...it, facts: it.facts.filter((f) => passes(f, x)) }))
    .filter((it) => it.facts.length > 0);
}

export const parseFilters = (q: URLSearchParams): Filters => ({
  q: q.get('q') ?? '',
  cats: (q.get('cats') ?? '').split(',').filter(Boolean),
  view: (VIEWS as readonly string[]).includes(q.get('view') ?? '') ? (q.get('view') as ViewName) : 'All',
  flag: q.get('flag') ?? '',
  doc: q.get('doc') ?? '',
  hideReplaced: q.get('replaced') !== 'show',
});

export interface Extra {
  relations?: { id: string; kind: string; rejected?: boolean; from: { fact_id: string; doc_id: string }; to: { fact_id: string; doc_id: string } }[];
  votes?: string[];
  agreement?: string;
  origin?: string;
  playbook?: string;
  replaced_by?: string;
  problems?: unknown[];
  conflicts?: string[];
  corrections?: { id: string; op: string; at: string; reason?: string }[];
  original?: { text?: string } | null;
}
export const extra = (f: Fact) => f as Fact & Extra;

/** Page numbers as the summaries give them ("1; 8"): documents without pages (calls, notes) have page 0, which is left out. */
export const pagesOf = (pages: string) => pages.split(';').map((p) => p.trim()).filter((p) => p && p !== '0').join('; ');

/** "page 8", or nothing for a document that has no pages: the server labels those "0". */
export const pageText = (c: Citation | undefined) => (!c || !c.page || c.page_label === '0' ? '' : `page ${c.page_label || c.page}`);
