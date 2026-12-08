// What the outline page says in words, and the chat messages it sends, kept apart from the drawing so they can be tested.
import type { OutlineDue, OutlineGroup, OutlineInstruction, OutlineItem, OutlinePage, OutlinePagePart, OutlineSubsection } from '../api/types';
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

/** The line's words, labels included: what it reads as. */
export const pieceText = (pieces: Piece[]): string => pieces.map((x) => (typeof x === 'string' ? x : x.label)).join('');

/** "R1, R2" as pieces. */
const labelList = (labels: string[]): Piece[] => labels.flatMap((label, i) => (i ? [', ', { label }] : [{ label }]));

/** "R1: <text>"; a pass/fail condition says so and names its requirement twin, which is not listed again:
 * "G1 (pass/fail, same as R5): <text>". */
export function itemLine(x: Pick<OutlineItem, 'label' | 'list' | 'text'> & { same_as?: string }): Piece[] {
  const notes: Piece[][] = [x.list === 'gate' ? ['pass/fail'] : [], x.same_as ? ['same as ', { label: x.same_as }] : []].filter((n) => n.length);
  const between = notes.length ? [' (', ...notes.flatMap((n, i) => (i ? [', ', ...n] : n)), ')'] : [];
  return [{ label: x.label }, ...between, `: ${x.text}`];
}

/** "R2: <text>, answered in full at <title of the part>" (the part's key when the outline has no such part). */
export function alsoLine(x: OutlineItem, parts: OutlinePagePart[]): Piece[] {
  const at = x.main === 'whole' ? 'the whole response' : parts.find((p) => p.key === x.main)?.title ?? x.main;
  return [...itemLine(x), `, answered in full at ${at}`];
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

/** A part's kind and whose it is: "form · the buyer's", "section · proposed". */
export const partKind = (p: OutlinePagePart): string => `${p.kind} · ${p.proposed ? 'proposed' : "the buyer's"}`;

/** The parts under their volume or group, groups in order (a group with no part still shows its rules), then the parts of no
 * group under `group: null`, each in the outline's order. */
export function groupedParts(parts: OutlinePagePart[], groups: OutlineGroup[]): { group: OutlineGroup | null; parts: OutlinePagePart[] }[] {
  const keys = new Set(groups.map((g) => g.key));
  const out: { group: OutlineGroup | null; parts: OutlinePagePart[] }[] = groups.map((g) => ({ group: g, parts: parts.filter((p) => p.group === g.key) }));
  const loose = parts.filter((p) => !keys.has(p.group));
  if (loose.length) out.push({ group: null, parts: loose });
  return out;
}
