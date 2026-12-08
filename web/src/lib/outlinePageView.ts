// What the outline page says in words, and the chat messages it sends, kept apart from the drawing so they can be tested.
import type { OutlineDue, OutlineGroup, OutlineInstruction, OutlineItem, OutlinePage, OutlinePagePart, OutlinePlan, OutlineSubsection } from '../api/types';
import { dayText } from './dates';

/** The message the page's box sends, with the customer's words after it. */
export const changeMessage = (words: string): string => `Change the outline: ${words}`;

/** The message the empty page's button sends. */
export const MAKE_MESSAGE = 'Make an outline of the whole response.';

/** The message a Withdraw button sends for instruction `i`. */
export const withdrawMessage = (i: OutlineInstruction): string => `Withdraw my instruction ${i.id} ("${i.words}").`;

/** "Made 3 Mar 2027 · the whole response" (no about, no dot). */
export const madeLine = (created: string, about: string): string => `Made ${dayText(created)}${about ? ` · ${about}` : ''}`;

/** "Applied", "Not applied: <reason>" or "Withdrawn on 7 Dec 2026" ("Withdrawn" when the date is not known). */
export function instructionState(i: OutlineInstruction): string {
  if (i.state === 'applied') return 'Applied';
  if (i.state === 'withdrawn') return i.withdrawn_at ? `Withdrawn on ${dayText(i.withdrawn_at)}` : 'Withdrawn';
  return i.reason ? `Not applied: ${i.reason}` : 'Not applied';
}

/** "Due: <value> (<document>)", "Due: <value> (set by the team on 2 Mar 2027)" or "Due: <value> (from our own records)". */
export function dueLine(due: OutlineDue): string {
  if (due.source === 'team') return `Due: ${due.value} (set by the team${due.set_on ? ` on ${dayText(due.set_on)}` : ''})`;
  if (due.source === 'internal') return `Due: ${due.value} (from our own records)`;
  return due.doc ? `Due: ${due.value} (${due.doc})` : `Due: ${due.value}`;
}

/** A line as the page draws it: words, and item labels, which the page draws as links to their facts. */
export type Piece = string | { label: string };

/** "R1, R2" as pieces. */
const labelList = (labels: string[]): Piece[] => labels.flatMap((label, i) => (i ? [', ', { label }] : [{ label }]));

/** "R1: <text>"; a pass/fail condition says so and names its requirement twin, which is not listed again:
 * "G1 (pass/fail, same as R5): <text>". */
export function itemLine(x: Pick<OutlineItem, 'label' | 'list' | 'text'> & { same_as?: string }): Piece[] {
  const notes: Piece[][] = [x.list === 'gate' ? ['pass/fail'] : [], x.same_as ? ['same as ', { label: x.same_as }] : []].filter((n) => n.length);
  const between = notes.length ? [' (', ...notes.flatMap((n, i) => (i ? [', ', ...n] : n)), ')'] : [];
  return [{ label: x.label }, ...between, `: ${x.text}`];
}

/** A line of a must-show point or a subsection with the items it is for: "The hours (R1, R2)". */
export const mustShowLine = (m: { text: string; labels: string[] }): Piece[] => (m.labels.length ? [`${m.text} (`, ...labelList(m.labels), ')'] : [m.text]);

/** A subsection of a part the plan splits: "Hours of service (proposed) (R1, R2)". */
export const subsectionLine = (s: OutlineSubsection): Piece[] => mustShowLine({ text: s.proposed ? `${s.title} (proposed)` : s.title, labels: s.labels });

/** Every label on the page with its facts, from every item the outline lists (an item without facts is left out). */
export function factIdsByLabel(o: OutlinePage): Map<string, string[]> {
  const out = new Map<string, string[]>();
  const add = (xs: OutlineItem[]) => xs.forEach((x) => { const ids = x.fact_ids ?? []; if (ids.length && !out.has(x.label)) out.set(x.label, ids); });
  o.parts.forEach((p) => { add(p.items); add(p.also); add(p.criteria); });
  o.groups.forEach((g) => add(g.rules));
  [o.whole, o.whole_criteria, o.sending, o.left_out, o.no_response, o.not_criteria, o.not_placed].forEach(add);
  return out;
}

// ---- The page's own data: the items by label, where each sits, the views the nav opens, and what each view lists. ----

/** What the page reads of an outline: the stored page's lists, with parts that may carry a run's state. */
export type OutlineData = Pick<OutlinePage, 'groups' | 'whole' | 'whole_criteria' | 'sending' | 'left_out' | 'no_response' | 'not_criteria' | 'not_placed' | 'conflicts'> & { parts: OutlinePagePart[] };

/** A must-show point; `headline` is the plan step's short line for it (older outlines have none). */
export type Point = Omit<OutlinePlan['must_show'][number], 'headline'> & { headline?: string };

/** A part title for display: no trailing "." or ":". */
export const cleanTitle = (t: string): string => t.trim().replace(/[\s.:]+$/, '');

/** A must-show text without its trailing "(R1, R2)", which the labels under it say. */
export function pointText(m: Point): string {
  const t = m.text.trim();
  const at = t.lastIndexOf(' (');
  if (at > 0 && t.endsWith(')') && t.slice(at + 2, -1).split(/,\s*/).every((l) => m.labels.includes(l))) return t.slice(0, at);
  return t;
}

/** The short line of a point: its `headline`, or the first clause of its text (about 8 words, with "…" when cut). */
export function headlineOf(m: Point): string {
  if (m.headline?.trim()) return m.headline.trim();
  const words = pointText(m).split(/\s+/).filter(Boolean);
  const clause = words.join(' ').split(/[.;:,]\s/)[0].split(/\s+/);
  const kept = clause.slice(0, 8);
  return kept.join(' ') + (kept.length < words.length ? '…' : '');
}

/** A text cut to about `n` characters at a word, with "…". */
export const short = (t: string, n = 110): string => (t.length <= n ? t : `${t.slice(0, n).replace(/\s+\S*$/, '')}…`);

/** The number of each section among the sections, in order (1, 2, 3...). Forms, attachments and tables have none. */
export function sectionNumbers(parts: { key: string; kind: string }[]): Record<string, number> {
  const out: Record<string, number> = {};
  parts.filter((p) => p.kind === 'section').forEach((p, i) => { out[p.key] = i + 1; });
  return out;
}

/** Where an item sits, in one word. */
export type Place = 'parts' | 'whole' | 'group' | 'sending' | 'left' | 'none' | 'notplaced' | 'c-parts' | 'c-whole' | 'c-not';

export const PLACE_NAME: Record<Place, string> = {
  parts: 'In parts', whole: 'Whole response', group: 'Volume rules', sending: 'Sending', left: 'Left out', none: 'Needs no response', notplaced: 'Not placed',
  'c-parts': 'Scored in parts', 'c-whole': 'Scored across the whole response', 'c-not': 'Not a criterion',
};

/** One item with where it sits: `main` is the key of its main place (a part, "whole" or a group), `also` the other parts that mention it. */
export interface Entry { item: OutlineItem; place: Place; main: string; also: string[] }

/** Every item by label, one entry each, from its main record. A criterion listed in a part is scored there; the other lists win otherwise. */
export function indexItems(o: OutlineData): Map<string, Entry> {
  const out = new Map<string, Entry>();
  const add = (items: OutlineItem[], place: Place, main: (x: OutlineItem) => string) => {
    for (const item of items) {
      const was = out.get(item.label);
      if (was && was.place !== 'c-parts') continue;
      out.set(item.label, { item, place, main: main(item), also: [] });
    }
  };
  o.parts.forEach((p) => add(p.items, 'parts', (x) => x.main || p.key));
  o.groups.forEach((g) => add(g.rules, 'group', () => g.key));
  add(o.whole, 'whole', () => 'whole');
  add(o.sending, 'sending', () => '');
  add(o.left_out, 'left', () => '');
  add(o.no_response, 'none', () => '');
  add(o.not_placed, 'notplaced', () => '');
  o.parts.forEach((p) => add(p.criteria, 'c-parts', () => ''));
  add(o.whole_criteria, 'c-whole', () => 'whole');
  add(o.not_criteria, 'c-not', () => '');
  for (const e of out.values()) e.also = e.item.places.filter((k) => k !== e.main);
  for (const p of o.parts) for (const a of p.also) {
    const e = out.get(a.label);
    if (e && !e.also.includes(p.key) && e.main !== p.key) e.also.push(p.key);
  }
  return out;
}

/** The name of a place key: a part's cleaned title, "Whole response", a group's title, or the key itself. */
export function placeTitle(key: string, o: Pick<OutlineData, 'parts' | 'groups'>): string {
  if (key === 'whole') return 'Whole response';
  const part = o.parts.find((p) => p.key === key);
  if (part) return cleanTitle(part.title);
  return o.groups.find((g) => g.key === key)?.title ?? key;
}

export const typeName = (l: OutlineItem['list']): string => (l === 'gate' ? 'Pass/fail' : l === 'criterion' ? 'Criterion' : l === 'requirement' ? 'Requirement' : 'Item');

/** An item's place in a short line: "Answered in Pricing", "Left out", "Scored in 2 parts". */
export function whereLine(e: Entry, o: Pick<OutlineData, 'parts' | 'groups'>): string {
  switch (e.place) {
    case 'parts': return `Answered in ${placeTitle(e.main, o)}`;
    case 'group': return `Applies to all of ${placeTitle(e.main, o)}`;
    case 'c-parts': return `Scored in ${e.item.places.length} part${e.item.places.length === 1 ? '' : 's'}`;
    default: return PLACE_NAME[e.place];
  }
}

/** The status of an item in a word, for the table and its filter. */
export type Status = 'answered' | 'whole' | 'volume rule' | 'sending' | 'left out' | 'no response' | 'scored' | 'not a criterion' | 'not placed';

export const STATUS_LABEL: Record<Status, string> = {
  answered: 'Answered in a part', whole: 'Whole response', 'volume rule': 'Volume rule', sending: 'Sending', 'left out': 'Left out', 'no response': 'Needs no response',
  scored: 'Scored', 'not a criterion': 'Not a criterion', 'not placed': 'Not placed',
};

export function statusOf(e: Entry): Status {
  switch (e.place) {
    case 'parts': return 'answered';
    case 'whole': return 'whole';
    case 'group': return 'volume rule';
    case 'sending': return 'sending';
    case 'left': return 'left out';
    case 'none': return 'no response';
    case 'notplaced': return 'not placed';
    case 'c-not': return 'not a criterion';
    default: return 'scored';
  }
}

export const STATUSES = Object.keys(STATUS_LABEL) as Status[];

// ---- the views ----

export type LeftTab = 'left' | 'none' | 'not' | 'placed';
export const LEFT_TABS: { key: LeftTab; label: string; why: string }[] = [
  { key: 'left', label: 'Left out', why: 'The assistant left these out of the response; each has its reason.' },
  { key: 'none', label: 'Needs no response', why: 'Nothing to write for these: each has its reason.' },
  { key: 'not', label: 'Not criteria', why: 'They look like criteria but do not score the response.' },
  { key: 'placed', label: 'Not placed', why: 'Items the assistant could not place.' },
];

export type View =
  | { t: 'needs' } | { t: 'summary' } | { t: 'instr' } | { t: 'all' } | { t: 'whole' } | { t: 'sending' } | { t: 'drafting' } | { t: 'fixed' }
  | { t: 'left'; tab: LeftTab } | { t: 'part'; key: string };

const NAMES: Record<Exclude<View['t'], 'part' | 'left'>, string> = { needs: 'needs', summary: 'summary', instr: 'instructions', all: 'all', whole: 'whole', sending: 'sending', drafting: 'drafting', fixed: 'fixed' };

/** A view as the URL says it: `view`, and `tab` for the left-out lists. */
export function viewParams(v: View): { view: string; tab?: string } {
  if (v.t === 'part') return { view: `part:${v.key}` };
  if (v.t === 'left') return { view: 'leftout', tab: v.tab };
  return { view: NAMES[v.t] };
}

/** The view the URL names, or null when it names none that exists (a part the outline does not have, a word it does not know). */
export function viewFromParams(view: string | null, tab: string | null, partKeys: string[]): View | null {
  if (!view) return null;
  if (view.startsWith('part:')) { const key = view.slice(5); return partKeys.includes(key) ? { t: 'part', key } : null; }
  if (view === 'leftout') return { t: 'left', tab: LEFT_TABS.find((x) => x.key === tab)?.key ?? 'left' };
  const t = (Object.keys(NAMES) as (keyof typeof NAMES)[]).find((k) => NAMES[k] === view);
  return t ? { t } : null;
}

const LIST_VIEW: Partial<Record<Place, View>> = {
  whole: { t: 'whole' }, 'c-whole': { t: 'whole' }, sending: { t: 'sending' }, left: { t: 'left', tab: 'left' }, none: { t: 'left', tab: 'none' },
  'c-not': { t: 'left', tab: 'not' }, notplaced: { t: 'left', tab: 'placed' },
};

/** The view that shows an item: its part, the whole response, or the list it sits in. */
export function viewOfEntry(e: Entry, o: Pick<OutlineData, 'parts' | 'groups'>): View {
  const list = LIST_VIEW[e.place];
  if (list) return list;
  return viewOfPlace(e.place === 'c-parts' ? (e.item.places.find((k) => o.parts.some((p) => p.key === k)) ?? '') : e.main, o);
}

/** The view a place key opens: a part, the whole response, or the first part of a group (where its rules are listed). */
export function viewOfPlace(key: string, o: Pick<OutlineData, 'parts' | 'groups'>): View {
  if (key === 'whole') return { t: 'whole' };
  if (o.parts.some((p) => p.key === key)) return { t: 'part', key };
  const first = o.parts.find((p) => p.group === key);
  return first ? { t: 'part', key: first.key } : { t: 'needs' };
}

// ---- the nav ----

export interface NavSection { heading: string; group?: OutlineGroup; parts: OutlinePagePart[] }

/** The parts the nav lists, under headings: each volume (when the outline has any) with its parts, then the parts of no volume as
 *  "The response" (sections), "Forms to return" and "Attachments" (attachments and tables). Empty headings are left out. */
export function navSections<P extends OutlinePagePart>(o: { parts: P[]; groups: OutlineGroup[] }): (Omit<NavSection, 'parts'> & { parts: P[] })[] {
  const keys = new Set(o.groups.map((g) => g.key));
  const out: (Omit<NavSection, 'parts'> & { parts: P[] })[] = o.groups.map((g) => ({ heading: g.title, group: g, parts: o.parts.filter((p) => p.group === g.key) }));
  const loose = o.parts.filter((p) => !keys.has(p.group));
  const sections = loose.filter((p) => p.kind === 'section'), forms = loose.filter((p) => p.kind === 'form');
  const files = loose.filter((p) => p.kind !== 'section' && p.kind !== 'form');
  if (sections.length) out.push({ heading: 'The response', parts: sections });
  if (forms.length) out.push({ heading: 'Forms to return', parts: forms });
  if (files.length) out.push({ heading: 'Attachments', parts: files });
  return out.filter((s) => s.parts.length > 0 || (s.group?.rules.length ?? 0) > 0);
}

/** What the find box finds: the parts whose title or key it names, and the items whose label or words it names. A label needs a digit
 *  to match by its start ("R1" finds R1, R10, R12). */
export function findIn<P extends OutlinePagePart>(o: { parts: P[] }, index: Map<string, Entry>, q: string): { parts: P[]; items: Entry[] } {
  const t = q.trim().toLowerCase();
  if (!t) return { parts: [], items: [] };
  const parts = o.parts.filter((p) => p.key.toLowerCase() === t || p.title.toLowerCase().includes(t));
  const items = Array.from(index.values()).filter((e) => {
    const l = e.item.label.toLowerCase();
    return l === t || (l.startsWith(t) && /\d/.test(t)) || e.item.text.toLowerCase().includes(t);
  });
  return { parts, items };
}

// ---- Needs you, Summary, All items ----

/** What needs the user: the open questions, the open conflicts, the items left out and the items not placed, and how many in all. */
export function needsOf(o: Pick<OutlinePage, 'questions' | 'conflicts' | 'left_out' | 'not_placed'>): { questions: number; conflicts: number; leftOut: number; notPlaced: number; total: number } {
  const n = { questions: o.questions.length, conflicts: o.conflicts.length, leftOut: o.left_out.length, notPlaced: o.not_placed.length };
  return { ...n, total: n.questions + n.conflicts + n.leftOut + n.notPlaced };
}

export interface Segment { place: Place; label: string; n: number }
export interface Bar { title: string; total: number; segments: Segment[] }

/** The two bars of "where every item went": the items by place and the criteria by place. A volume rule has a segment only when there
 *  is one. */
export function summaryBars(index: Map<string, Entry>): { items: Bar; criteria: Bar } {
  const count = (p: Place) => Array.from(index.values()).filter((e) => e.place === p).length;
  const seg = (place: Place, label = PLACE_NAME[place]): Segment => ({ place, label, n: count(place) });
  const items = [seg('parts', 'In parts'), seg('whole'), seg('group'), seg('sending'), seg('left'), seg('none', 'No response'), seg('notplaced')].filter((s) => s.place !== 'group' || s.n > 0);
  const criteria = [seg('c-parts'), seg('c-whole', 'Scored across the whole'), seg('c-not')];
  const total = (xs: Segment[]) => xs.reduce((n, s) => n + s.n, 0);
  return { items: { title: 'Items', total: total(items), segments: items }, criteria: { title: 'Criteria', total: total(criteria), segments: criteria } };
}

export interface RowFilter { types: OutlineItem['list'][]; statuses: Status[]; onlyConflict: boolean; q: string }
export const NO_FILTER: RowFilter = { types: [], statuses: [], onlyConflict: false, q: '' };

/** The labels in their natural order: R2 before R10, requirements before pass/fail before criteria by letter. */
export const naturalOrder = (a: string, b: string): number => a[0].localeCompare(b[0]) || parseInt(a.slice(1), 10) - parseInt(b.slice(1), 10);

/** The rows of All items: every item, kept by the filter (type, status, with a conflict, the words in its label, text or reason), in label order. */
export function allRows(index: Map<string, Entry>, conflictLabels: Set<string>, f: RowFilter): Entry[] {
  const t = f.q.trim().toLowerCase();
  return Array.from(index.values())
    .filter((e) => (!f.types.length || f.types.includes(e.item.list)) && (!f.statuses.length || f.statuses.includes(statusOf(e)))
      && (!f.onlyConflict || conflictLabels.has(e.item.label))
      && (!t || e.item.label.toLowerCase().includes(t) || e.item.text.toLowerCase().includes(t) || e.item.reason.toLowerCase().includes(t)))
    .sort((a, b) => naturalOrder(a.item.label, b.item.label));
}

/** The labels of items an open conflict touches. */
export const conflictLabels = (conflicts: { labels: string[] }[]): Set<string> => new Set(conflicts.flatMap((c) => c.labels));

// ---- a part ----

/** How many of a part's answered items a must-show point covers, and the ones no point covers. */
export function coverage(p: Pick<OutlinePagePart, 'items' | 'plan'>): { covered: number; missing: OutlineItem[] } {
  const named = new Set((p.plan?.must_show ?? []).flatMap((m) => m.labels));
  const missing = p.items.filter((i) => !named.has(i.label));
  return { covered: p.items.length - missing.length, missing };
}

/** The part's kind in words. */
export const KIND_NAME: Record<string, string> = { section: 'Section', form: 'Form', attachment: 'Attachment', table: 'Table' };

/** What a part is called above its title: "Part 3 · S5", "Form · S9". */
export const partTop = (p: { key: string; kind: string }, no: number): string => `${no ? `Part ${no}` : (KIND_NAME[p.kind] ?? p.kind)} · ${p.key}`;

/** Whether the plan's "what it is" says something the title does not (compared ignoring case and punctuation). */
export function addsToTitle(whatItIs: string, title: string): boolean {
  const norm = (x: string) => x.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  return norm(whatItIs) !== '' && norm(whatItIs) !== norm(title);
}

/** The words of a conflict: its title, or for one from our own records only that it is one. */
export const conflictText = (c: { title: string; internal: boolean }): string => (c.internal ? 'An open conflict from our own records' : c.title);

/** What a part's row in the nav is called to a screen reader: "3. Pricing, 12 items, has an open conflict, proposed by the assistant". */
export function partRowName(p: { title: string; items: unknown[]; proposed: boolean }, no: number, conflicts: number, tag: string): string {
  return [`${no ? `${no}. ` : ''}${cleanTitle(p.title)}`, `${p.items.length} ${p.items.length === 1 ? 'item' : 'items'}`, tag, conflicts ? 'has an open conflict' : '', p.proposed ? 'proposed by the assistant' : ''].filter(Boolean).join(', ');
}
