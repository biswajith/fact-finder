import { CATEGORY_NAMES } from './categories';

export interface DiffPart { text: string; kind: 'same' | 'del' | 'ins' }

/** Word-level difference between two texts: what stayed, what was removed, what was added, in reading order.
 * Whitespace stays attached to the word before it, so joining every part's text rebuilds either side. */
export function wordDiff(before: string, after: string): DiffPart[] {
  const a = before.match(/\S+\s*/g) ?? [];
  const b = after.match(/\S+\s*/g) ?? [];
  const L = commonLengths(a, b);
  const out: DiffPart[] = [];
  const push = (text: string, kind: DiffPart['kind']) => {
    const last = out[out.length - 1];
    if (last && last.kind === kind) last.text += text;
    else out.push({ text, kind });
  };
  let i = 0, j = 0;
  while (i < a.length && j < b.length) {
    if (same(a[i], b[j])) { push(b[j], 'same'); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) push(a[i++], 'del');
    else push(b[j++], 'ins');
  }
  while (i < a.length) push(a[i++], 'del');
  while (j < b.length) push(b[j++], 'ins');
  return out;
}

const same = (x: string, y: string): boolean => x.trim() === y.trim();

/** Longest common subsequence lengths over words, from the end: texts here are a sentence or two, so the table stays small. */
function commonLengths(a: string[], b: string[]): number[][] {
  const L = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      L[i][j] = same(a[i], b[j]) ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  return L;
}

/** A field of a change as a person reads it: category codes become their names, lists are joined. */
export function fieldValue(field: string, v: unknown): string {
  if (field === 'category' && typeof v === 'string') return CATEGORY_NAMES[v] ?? v;
  if (Array.isArray(v)) return v.length ? v.join(', ') : 'none';
  if (v === '' || v === null || v === undefined) return 'empty';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

/** A field's name in words: "citation_ids" -> "Citations". */
export function fieldName(field: string): string {
  const names: Record<string, string> = { citation_ids: 'Citations', text: 'Text', category: 'Category', flags: 'Flags', note: 'Note' };
  return names[field] ?? (field[0].toUpperCase() + field.slice(1)).replace(/_/g, ' ');
}

const OP_LABEL: Record<string, string> = {
  edit: 'Edited a fact', delete: 'Deleted a fact', restore: 'Restored a fact', add: 'Added a fact', raise: 'Found a conflict',
  resolve: 'Resolved a conflict', reopen: 'Reopened a conflict', undo: 'Undid a change', reject_relation: 'Rejected a link', ungroup: 'Ungrouped statements', matrix: 'Changed the compliance matrix',
  set_value: 'Set a value',
};

export const opLabel = (op: string): string => OP_LABEL[op] ?? op;

/** Who made a change: the chat's tools, or the person on the screen. */
export const whoMade = (source: string): string => (source === 'chat' ? 'The chat' : 'You');

/** "25 Nov, 14:51" from an ISO time; an empty string for one that is not a date. */
export function whenMade(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

/** A change can be undone while it stands: not already undone, and not an undo itself. */
export const canUndo = (c: { undone: boolean; op: string }): boolean => !c.undone && c.op !== 'undo';

const str = (v: unknown): string => (typeof v === 'string' ? v : '');

export interface ChangeDetails {
  before: Record<string, unknown>; conflictTitle: string; choice: string; description: string;
  /** The page of the fact's first citation; empty when the change is not on a fact or the fact has no citation. */
  page: string;
  /** Who undid the change and when; empty while it stands. */
  undoneBy: string; undoneAt: string;
  /** What a choice changed, one line each, naming the fact or value. */
  effects: string[];
  /** The name of the value a set value sets ("Contract: Term"); empty for any other change. */
  valueName: string;
}

/** What a change's record says beyond the fields the schema names: the fields before it, a conflict's title and choice, a
 * value's words, the fact's page, who undid it and when, and what a choice changed. */
export function detailsOf(c: Record<string, unknown>): ChangeDetails {
  const before = c.before && typeof c.before === 'object' && !Array.isArray(c.before) ? (c.before as Record<string, unknown>) : {};
  return {
    before, conflictTitle: str(c.conflict_title), choice: str(c.choice), description: str(c.description), page: str(c.fact_page),
    undoneBy: c.undone_source ? whoMade(str(c.undone_source)) : '', undoneAt: str(c.undone_at),
    effects: Array.isArray(c.effects) ? c.effects.filter((x): x is string => typeof x === 'string') : [],
    valueName: str(c.value_name),
  };
}
