// The compliance matrix page's pure helpers: how rows are grouped, how a place and its status read.
import type { MatrixPlace, MatrixRow, MatrixView } from '../api/types';

export type GroupBy = 'part' | 'block';
export const GROUPS: { key: GroupBy; label: string }[] = [
  { key: 'part', label: 'By proposal section' },
  { key: 'block', label: 'By RFP section' },
];

export function groupOf(raw: string | null): GroupBy {
  return raw === 'block' ? 'block' : 'part';
}

export const STATUS_LABEL: Record<string, string> = {
  confirmed: 'Confirmed',
  cited: 'The RFP says so',
  suggested: 'Suggested',
};

export const ANSWERS = [
  { key: 'comply', label: 'Comply' },
  { key: 'partial', label: 'Partial' },
  { key: 'exception', label: 'Exception' },
  { key: 'roadmap', label: 'Roadmap' },
] as const;

export const KIND_LABEL: Record<string, string> = {
  instructions: 'Instructions',
  scope: 'Scope',
  evaluation: 'Evaluation',
  'buyer form': "Buyer's form",
  'return form': 'Form to return',
  contract: 'Contract',
  rules: 'Rules',
  schedule: 'Schedule',
  background: 'Background',
};

/** A place in words, with "Not in the proposal" for none. */
export function placeLabel(view: Pick<MatrixView, 'places'>, target: string): string {
  return view.places[target] ?? target;
}

/** Whether a place still waits for a person: anything not confirmed. */
export function needsConfirm(p: MatrixPlace): boolean {
  return p.targets.length > 0 && p.status !== 'confirmed';
}

/** The rows under each heading: by the first part that answers them (in outline order), or by their RFP block. */
export function groupRows(view: MatrixView, by: GroupBy): [string, MatrixRow[]][] {
  const out = new Map<string, MatrixRow[]>();
  if (by === 'part') {
    for (const key of Object.keys(view.places)) out.set(placeLabel(view, key), []);
    for (const r of view.rows) out.get(placeLabel(view, r.place.targets[0] ?? ''))?.push(r);
  } else {
    const labels = new Map(view.blocks.map((b) => [b.key, b.label]));
    for (const r of view.rows) {
      const label = labels.get(r.block) ?? r.ref;
      out.set(label, [...(out.get(label) ?? []), r]);
    }
  }
  return [...out.entries()].filter(([, rows]) => rows.length > 0);
}

/** Search over a row's reference, its text and the buyer's words. */
export function matches(r: MatrixRow, q: string): boolean {
  const needle = q.trim().toLowerCase();
  return !needle || [r.ref, r.text, r.source].some((s) => s.toLowerCase().includes(needle));
}

/** What drafting will ask the model, in words. */
export function planText(plan: MatrixView['plan']): string {
  const parts: string[] = [];
  if (plan.blocks.length) parts.push(`cut ${plan.blocks.length} document${plan.blocks.length === 1 ? '' : 's'} into sections`);
  if (plan.crosswalk) parts.push('say where each section is answered');
  if (plan.places) parts.push(`suggest a place for each row its section does not place (${plan.places} call${plan.places === 1 ? '' : 's'})`);
  return parts.join(', then ');
}

/** The counts the page head shows. */
export function counts(view: MatrixView): { rows: number; open: number; answered: number } {
  return {
    rows: view.rows.length,
    open: view.rows.filter((r) => needsConfirm(r.place)).length,
    answered: view.rows.filter((r) => r.answer).length,
  };
}

/** The draft button and its dialog, in words: what the model will be asked and how many calls that is. */
export function draftCopy(view: Pick<MatrixView, 'plan' | 'docs'>): { button: string; title: string; action: string; body: string; again: boolean } {
  const again = view.plan.calls === 0;
  const n = again ? view.docs.length + 2 : view.plan.calls;
  const calls = `${n} model call${n === 1 ? '' : 's'}`;
  const what = again ? 'read every document again and redo every step' : planText(view.plan);
  const after = again ? 'The drafted places are replaced; your own decisions are kept.' : 'Nothing is settled until you confirm it.';
  return {
    again,
    button: again ? 'Draft again' : `Draft the matrix (${calls})`,
    title: again ? 'Draft the matrix again?' : 'Draft the matrix?',
    action: `Ask the model (${again ? 'about ' : ''}${calls})`,
    body: `The model will ${what}. It costs tokens. ${after}`,
  };
}

/** The page head's line under the title. */
export function headLine(view: MatrixView | undefined): string {
  if (!view || !view.docs.some((d) => d.status === 'read')) return 'What the proposal must answer and where, drafted from the buyer’s documents. For the buyer.';
  const c = counts(view);
  return `${c.rows} requirements the proposal must answer. ${c.open} places wait for your check; ${c.answered} rows answered.`;
}

/** Where a row comes from, in words: the document, the RFP section and the page. */
export function rowWhere(view: Pick<MatrixView, 'documents' | 'blocks'>, r: MatrixRow): string {
  const doc = view.documents.find((d) => d.no === r.doc_no)?.label ?? '';
  const block = view.blocks.find((b) => b.key === r.block)?.label ?? '';
  return [doc, block, r.page ? `p. ${r.page}` : ''].filter(Boolean).join(', ');
}
