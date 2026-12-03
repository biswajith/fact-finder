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
  cited: 'Cites the RFP',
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

/** A place target in words: the server's name for it ("Whole proposal", "Not in the proposal", a proposal section), or the target itself when the server names none. */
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

/** The counts the page head shows. */
export function counts(view: MatrixView): { rows: number; open: number; answered: number } {
  return {
    rows: view.rows.length,
    open: view.rows.filter((r) => needsConfirm(r.place)).length,
    answered: view.rows.filter((r) => r.answer).length,
  };
}

/** The draft button and its dialog, in words: what the model is asked and at most how many calls that is. */
export function draftCopy(view: Pick<MatrixView, 'calls' | 'redo_calls'>): { button: string; title: string; action: string; body: string; again: boolean } {
  const again = view.calls === 0;
  const n = again ? view.redo_calls : view.calls;
  const calls = `up to ${n} model call${n === 1 ? '' : 's'}`;
  const what = again ? 'draft every step again' : 'cut the buyer\u2019s documents into sections, say where each is answered, and place the rows that need it';
  const after = again ? 'The drafted places are replaced; your own decisions are kept.' : 'Nothing is settled until you confirm it.';
  return {
    again,
    button: again ? 'Draft again' : `Draft the matrix (${calls})`,
    title: again ? 'Draft the matrix again?' : 'Draft the matrix?',
    action: `Ask the model (${calls})`,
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
