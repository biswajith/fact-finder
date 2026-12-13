// The Plan table's data: one row model for the table and the CSV (sections in the buyer's order, each with its requirements, then the groups
// outside the sections), its filters and quick selects, the summary line, the page-limit check, and the values a bulk change sends and undoes.
import type { OutlineItem, OutlinePlanningInput } from '../api/types';
import type { LivePart, LiveState, Phase } from './outlineLive';
import { KIND_NAME, cleanTitle } from './outlinePageView';

export type Field = 'owner' | 'reviewer' | 'budget' | 'due' | 'status';
/** The fields a section row edits, in the order the table shows them, with the name each has on the page. */
export const FIELDS: { key: Field; name: string }[] = [
  { key: 'owner', name: 'Owner' }, { key: 'reviewer', name: 'Reviewer' }, { key: 'budget', name: 'Pages' }, { key: 'due', name: 'Draft due' }, { key: 'status', name: 'Status' },
];
export const STATUS_LIST = ['Not started', 'Writing', 'In review', 'Done'] as const;
export type SectionStatus = (typeof STATUS_LIST)[number];

/** One requirement (or pass/fail condition, or whole-response criterion) under its section or group. */
export interface ReqRow { item: OutlineItem; pass: boolean; criterion: boolean; heading: string }

/** How far a section's counts can be trusted: `done` is final, `growing` is what has landed so far ("3+"), `unknown` is not counted yet ("…"). */
export type Counting = 'done' | 'growing' | 'unknown';

export interface SectionRow { t: 'section'; key: string; no: number; part: LivePart; scoredBy: string[]; reqs: ReqRow[]; total: number; gates: number; also: OutlineItem[]; counting: Counting }
export interface GroupRow { t: 'group'; key: 'whole' | 'sending' | 'left'; title: string; note: string; owner: string | null; reqs: ReqRow[] }
export type PlanRow = SectionRow | GroupRow;

/** The numbers in a heading's start ("4.2 Project Objective" is [4, 2]); a heading with none sorts last. */
const headNumber = (h: string): number[] => (h.match(/^[\d.]+/)?.[0] ?? '999').split('.').filter(Boolean).map(Number);

function byHeading(a: ReqRow, b: ReqRow): number {
  const x = headNumber(a.heading);
  const y = headNumber(b.heading);
  for (let k = 0; k < Math.max(x.length, y.length); k++) {
    const d = (x[k] ?? -1) - (y[k] ?? -1);
    if (d) return d;
  }
  return a.heading.localeCompare(b.heading) || Number(b.pass) - Number(a.pass);
}

export const reqRow = (item: OutlineItem): ReqRow => ({ item, pass: item.list === 'gate', criterion: item.list === 'criterion', heading: item.heading });

/** A section's requirements grouped by the buyer's heading in the buyer's order, a pass/fail condition first in its heading. */
export const orderedReqs = (items: OutlineItem[]): ReqRow[] => items.map(reqRow).sort(byHeading);

/** What a run says of itself that the rows depend on: a full make has a step, a change in words has none. */
export interface RunShape { full: boolean; phase: Phase }

/** Whether a section's counts are final in a run: in a full make they are not counted before the items are placed, grow while they are
 *  placed, and are final from the check on; in a change in words only a part being placed again is growing. */
export function countingOf(run: RunShape | null, part: Pick<LivePart, 'state'>): Counting {
  if (!run) return 'done';
  if (!run.full) return part.state === 'placing' ? 'growing' : 'done';
  if (run.phase === 'place') return 'growing';
  return run.phase === 'check' || run.phase === 'finish' ? 'done' : 'unknown';
}

/** Whether a group row shows in a run: a full make shows one once it has an item, and all of them from the check on. */
const groupShown = (run: RunShape | null, g: GroupRow): boolean => !run || !run.full || g.reqs.length > 0 || run.phase === 'check' || run.phase === 'finish';

/** Every row of the plan: the sections in the outline's order, then Whole response, Packaging and sending and Left out. In a run,
 *  each section says how far its counts can be trusted, and a group with nothing yet is left out. */
export function planRows(o: LiveState, numbers: Record<string, number>, run: RunShape | null = null): PlanRow[] {
  const sections: SectionRow[] = o.parts.map((part) => {
    const reqs = orderedReqs(part.items);
    return {
      t: 'section', key: part.key, no: numbers[part.key] ?? 0, part, scoredBy: part.criteria.map((c) => c.label), reqs, total: reqs.length, gates: reqs.filter((r) => r.pass).length,
      also: part.also, counting: countingOf(run, part),
    };
  });
  const groups: GroupRow[] = [
    { t: 'group', key: 'whole', title: 'Whole response', note: 'Applies to every section', owner: o.owners.whole, reqs: [...o.whole, ...o.whole_criteria].map(reqRow) },
    { t: 'group', key: 'sending', title: 'Packaging and sending', note: 'For the proposal manager', owner: o.owners.sending, reqs: o.sending.map(reqRow) },
    { t: 'group', key: 'left', title: 'Left out', note: 'Each with its reason', owner: null, reqs: o.left_out.map(reqRow) },
  ];
  return [...sections, ...groups.filter((g) => groupShown(run, g))];
}

// ---- the toolbar's filters

export interface PlanFilter { owner: string; gate: boolean; q: string }
/** `owner`: "" everyone, "-" no owner, else a name. */
export const NO_PLAN_FILTER: PlanFilter = { owner: '', gate: false, q: '' };
export const NO_OWNER = '-';

/** Whether a requirement row stays under the filter: pass/fail only, and the words in its label, text, heading or reason. */
export function reqMatches(r: ReqRow, f: Pick<PlanFilter, 'gate' | 'q'>): boolean {
  if (f.gate && !r.pass) return false;
  const t = f.q.trim().toLowerCase();
  return !t || [r.item.label, r.item.text, r.heading, r.item.reason].some((x) => x.toLowerCase().includes(t));
}

/** Whether the filter is on requirements (pass/fail only, or a search). */
export const narrows = (f: PlanFilter): boolean => f.gate || f.q.trim() !== '';

/** The keys of the rows shown open. The table starts folded: a row is open only when the user opened it (`fold`). While a filter on requirements is
 *  on, or while the outline is made, every row is open, so a match or an arriving requirement is never hidden; the fold comes back after. */
export function openRows(rows: PlanRow[], fold: ReadonlySet<string>, f: PlanFilter, running: boolean): Set<string> {
  return new Set(rows.filter((r) => running || narrows(f) || fold.has(r.key)).map((r) => r.key));
}

/** The rows the filters keep. An owner filter keeps only the sections of that owner (or of none). A filter on requirements keeps the
 *  requirements that match and drops the sections and groups with none. */
export function visibleRows(rows: PlanRow[], f: PlanFilter): PlanRow[] {
  const narrowing = narrows(f);
  const out: PlanRow[] = [];
  for (const r of rows) {
    if (f.owner && !ownerKept(r, f.owner)) continue;
    const reqs = r.reqs.filter((x) => reqMatches(x, f));
    if (narrowing && reqs.length === 0) continue;
    out.push(r.t === 'section' ? { ...r, reqs, also: narrowing ? [] : r.also } : { ...r, reqs });
  }
  return out;
}

/** Whether the owner filter keeps a row: only a section of that owner ("-": of none); a group has no section's owner and is dropped. */
const ownerKept = (r: PlanRow, owner: string): boolean => r.t === 'section' && (owner === NO_OWNER ? r.part.owner === '' : r.part.owner === owner);

/** The names of the owners the owner filter lists, sorted. */
export const ownerNames = (parts: { owner: string }[]): string[] => Array.from(new Set(parts.map((p) => p.owner).filter(Boolean))).sort((a, b) => a.localeCompare(b));

/** Quick selects: the sections of this kind, by key. */
export type Quick = 'all' | 'noowner' | 'noreviewer' | 'notstarted';
const QUICK: Record<Quick, (p: LivePart) => boolean> = { all: () => true, noowner: (p) => !p.owner, noreviewer: (p) => !p.reviewer, notstarted: (p) => p.status === 'Not started' };
export const quickSelect = (parts: LivePart[], kind: Quick): string[] => parts.filter(QUICK[kind]).map((p) => p.key);

// ---- the summary line and the page-limit line

export interface PlanStats {
  sections: number; owned: number; reviewed: number; selfReview: number; dated: number; pages: number; requirements: number; gates: number;
  status: Record<SectionStatus, number>;
}

export function planStats(parts: LivePart[]): PlanStats {
  const items = parts.flatMap((p) => p.items);
  const status = Object.fromEntries(STATUS_LIST.map((s) => [s, parts.filter((p) => p.status === s).length])) as Record<SectionStatus, number>;
  return {
    sections: parts.length, owned: parts.filter((p) => p.owner).length, reviewed: parts.filter((p) => p.reviewer).length, selfReview: parts.filter((p) => p.owner_is_reviewer).length,
    dated: parts.filter((p) => p.due).length, pages: parts.reduce((n, p) => n + (Number(p.budget) || 0), 0),
    requirements: items.filter((i) => i.list !== 'gate').length, gates: items.filter((i) => i.list === 'gate').length, status,
  };
}

/** The number of pages the buyer's page limit of a section names ("20 pages", "Maximum 15 pages"); null for a limit with no number of pages. */
export function pageLimit(limit: string): number | null {
  const m = limit.match(/(\d+)\s*pages?\b/i);
  return m ? Number(m[1]) : null;
}

export interface OverLimit { key: string; no: number; title: string; pages: number; limit: number }

/** The sections whose pages exceed the buyer's number of pages for that section. No shared limit is invented: a section with none is never over. */
export function overLimit(parts: LivePart[], numbers: Record<string, number>): OverLimit[] {
  return parts.flatMap((p) => {
    const limit = pageLimit(p.limit);
    const pages = Number(p.budget);
    return limit !== null && p.budget !== '' && pages > limit ? [{ key: p.key, no: numbers[p.key] ?? 0, title: cleanTitle(p.title), pages, limit }] : [];
  });
}

/** "section 5 has 14 of its 12 pages, 2 too many", for the line under the table. */
export const overWords = (x: OverLimit): string => `section ${x.no} has ${x.pages} of its ${x.limit} pages, ${x.pages - x.limit} too many`;

// ---- the CSV, from the same rows

const CSV_HEAD = ['Section no', 'Section', 'Kind', 'Scored by', 'Page limit', 'Pages', 'Owner', 'Reviewer', 'Draft due', 'Status', 'Requirement', 'Pass/fail', "Buyer's words", "Buyer's heading"];
const cell = (v: string | number): string => `"${String(v).replace(/"/g, '""')}"`;

/** One line per requirement with its section's columns first; a section or group with none has one line with the requirement columns empty. */
export function csvLines(rows: PlanRow[]): string[] {
  const lines = [CSV_HEAD.map(cell).join(',')];
  for (const r of rows) {
    const head: (string | number)[] = r.t === 'section'
      ? [r.no, cleanTitle(r.part.title), KIND_NAME[r.part.kind] ?? r.part.kind, r.scoredBy.join(' '), r.part.limit, r.part.budget, r.part.owner, r.part.reviewer, r.part.due, r.part.status]
      : ['', r.title, '', '', '', '', r.owner ?? '', '', '', ''];
    const reqs = r.reqs.length ? r.reqs.map((x) => [x.item.label, x.pass ? 'yes' : '', x.item.text, x.item.heading]) : [['', '', '', '']];
    for (const q of reqs) lines.push([...head, ...q].map(cell).join(','));
  }
  return lines;
}

/** The CSV file's text: a byte-order mark so Excel reads it as UTF-8, and CRLF line ends. */
const BOM = String.fromCharCode(0xfeff);
export const csvText = (rows: PlanRow[]): string => `${BOM}${csvLines(rows).join('\r\n')}\r\n`;

// ---- bulk changes and their Undo

/** The call that sets one field on these sections. */
export const bulkBody = (field: Field, keys: string[], value: string): OutlinePlanningInput => ({ parts: keys, set: { [field]: value } });

/** What a bulk change replaced, by section key, so Undo can put it back. */
export function previousOf(parts: LivePart[], keys: string[], field: Field): Record<string, string> {
  const by = new Map(parts.map((p) => [p.key, p]));
  return Object.fromEntries(keys.map((k) => [k, by.get(k)?.[field] ?? '']));
}

/** The calls that put the previous values back: one per distinct previous value, since a call sets one value on many sections. */
export function undoBodies(field: Field, previous: Record<string, string>): OutlinePlanningInput[] {
  const byValue = new Map<string, string[]>();
  for (const [key, was] of Object.entries(previous)) byValue.set(was, [...(byValue.get(was) ?? []), key]);
  return Array.from(byValue, ([was, keys]) => bulkBody(field, keys, was));
}

/** "Owner set to Jordan Lee on sections 1, 4, 6." or "Pages cleared on sections 3, 5." */
export function changedLine(field: Field, value: string, keys: string[], numbers: Record<string, number>): string {
  const name = FIELDS.find((f) => f.key === field)?.name ?? field;
  const nos = keys.map((k) => numbers[k]).filter((n) => n !== undefined).sort((a, b) => a - b);
  const where = nos.length ? `section${nos.length === 1 ? '' : 's'} ${nos.join(', ')}` : keys.map((k) => (k === 'sending' ? 'Packaging and sending' : 'Whole response')).join(', ');
  return `${name} ${value ? `set to ${value}` : 'cleared'} on ${where}.`;
}
