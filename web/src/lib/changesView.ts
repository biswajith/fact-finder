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
  set_value: 'Set a value', retire: 'Retired a team value', overview: 'Changed the Overview',
};

/** A change in words: "Read Addendum 1" for a document, whose fields carry its name; the choice a document made itself on a
 * team correction (DECISIONS 7.5) as "Addendum 1 applied (uploaded after the bid team's change)". */
export function opLabel(op: string, fields?: Record<string, unknown>, source?: string): string {
  const name = (key: string, otherwise: string): string => str(fields?.[key]) || otherwise;
  const named: Record<string, string> = { due: name('title', 'Due date'), document: `Read ${name('label', 'a document')}` };
  if (op === 'resolve' && source === 'document') return `${name('label', 'A document')} applied (uploaded after the bid team's change)`;
  return named[op] ?? OP_LABEL[op] ?? op;
}

/** Who made a change: the chat's tools, the document that raised it, or the person on the screen. */
export function whoMade(source: string, fields?: Record<string, unknown>): string {
  if (source === 'document') return str(fields?.label) || 'A document';
  return source === 'chat' ? 'The chat' : 'You';
}

/** "25 Nov, 14:51" from an ISO time; an empty string for one that is not a date. */
export function whenMade(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

/** The button of the due date row, which takes the other date: "Keep the typed date"; empty for any other row. */
export const dueAction = (c: { op: string; fields?: Record<string, unknown> }): string => (c.op === 'due' ? str(c.fields?.action) : '');

/** A change can be undone while it stands: not already undone, not an undo itself, and not what a document did (reject its link on the fact). */
export const canUndo = (c: { undone: boolean; op: string }): boolean => !c.undone && c.op !== 'undo' && c.op !== 'document' && c.op !== 'due';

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

export interface DocValue { key: string; name: string; before: string; after: string; fact_id: string }
export interface DocKept { key: string; name: string; value: string; fact_id: string }
export interface DocReplaced { fact_id: string; text: string; by_fact_id: string; by_text: string }
export interface DocRaised { id: string; title: string; said: string[] }
/** A team correction the document was weighed against: its conflict, the key or the edited fact, both values, and where it stands. */
export interface DocCorrection { conflict_id: string; title: string; key: string; fact_id: string; ours: string; theirs: string; status: string }
export interface DocChange {
  label: string; values: DocValue[]; kept: DocKept[]; replaced: DocReplaced[]; removed: { fact_id: string; text: string }[];
  stale: number; added: number; settled: { id: string; title: string }[]; raised: DocRaised[]; corrections: DocCorrection[];
}

const list = (v: unknown): Record<string, unknown>[] => (Array.isArray(v) ? v.filter((x): x is Record<string, unknown> => !!x && typeof x === 'object') : []);
const num = (v: unknown): number => (typeof v === 'number' ? v : 0);

/** What a document row of the feed holds, read from its fields. */
export function docOf(fields: Record<string, unknown>): DocChange {
  return {
    label: str(fields.label) || 'This document',
    values: list(fields.values).map((v) => ({ key: str(v.key), name: str(v.name), before: str(v.before), after: str(v.after), fact_id: str(v.fact_id) })),
    kept: list(fields.kept).map((k) => ({ key: str(k.key), name: str(k.name), value: str(k.value), fact_id: str(k.fact_id) })),
    replaced: list(fields.replaced).map((r) => ({ fact_id: str(r.fact_id), text: str(r.text), by_fact_id: str(r.by_fact_id), by_text: str(r.by_text) })),
    removed: list(fields.removed).map((r) => ({ fact_id: str(r.fact_id), text: str(r.text) })),
    stale: num(fields.stale), added: num(fields.added),
    settled: list(fields.settled).map((x) => ({ id: str(x.id), title: str(x.title) })),
    raised: list(fields.raised).map((x) => ({ id: str(x.id), title: str(x.title), said: Array.isArray(x.said) ? x.said.filter((s): s is string => typeof s === 'string' && s !== '') : [] })),
    corrections: list(fields.corrections).map((x) => ({
      conflict_id: str(x.conflict_id), title: str(x.title), key: str(x.key), fact_id: str(x.fact_id), ours: str(x.ours), theirs: str(x.theirs), status: str(x.status),
    })),
  };
}

const CORRECTION: Record<string, string> = {
  applied: "The documents' value applies", asked: 'Waiting for your choice', kept: 'Kept yours', 'asked the buyer': 'Asked the buyer',
};

/** Where a team correction the document met stands, in words: "Kept yours". */
export const correctionWords = (status: string): string => CORRECTION[status] ?? status;

/** The counts line of a document row, only the parts that are not zero: "12 facts partly replaced · 3 added · 1 conflict settled". */
export function docCounts(d: Pick<DocChange, 'stale' | 'added' | 'settled'>): string {
  const parts: string[] = [];
  if (d.stale) parts.push(`${d.stale} ${d.stale === 1 ? 'fact' : 'facts'} partly replaced`);
  if (d.added) parts.push(`${d.added} added`);
  if (d.settled.length) parts.push(`${d.settled.length} ${d.settled.length === 1 ? 'conflict' : 'conflicts'} settled`);
  return parts.join(' \u00b7 ');
}

/** How many replaced and removed facts a document row shows before "Show all". */
export const DOC_FACTS_SHOWN = 5;
