/** The Durham outline exactly as the real page receives it, plus an index of every item by label.
 *  The mock additions (open questions and instructions, which the capture does not have) are marked MOCK below. */
import raw from '../data/durham/outline-page.json';

export interface Item {
  label: string; list: 'requirement' | 'gate' | 'criterion'; text: string; same_as: string; main: string; places: string[];
  status: string; reason: string; say: string; nothing_to_write: boolean; conflicts: string[]; fact_ids: string[];
}
export interface Point { text: string; labels: string[] }
export interface Subsection { title: string; proposed: boolean; labels: string[] }
export interface Part {
  key: string; title: string; kind: 'section' | 'form' | 'attachment'; proposed: boolean; limit: string; group: string; purpose: string; buyer_words: string;
  returned_as: { name: string; purpose: string; parts: string[]; why: string }[];
  items: Item[]; also: Item[]; criteria: Item[]; plan_faults: string[]; guidance: { id: string; words: string }[];
  plan: { what_it_is: string; must_show: Point[]; risks: string[]; split: { decision: string; reason: string; at_part_level: string[]; subsections: Subsection[] } };
}
export interface Conflict { id: string; title: string; internal: boolean; labels: string[]; parts: string[] }
export interface Instruction { id: string; words: string; state: 'applied' | 'not_applied' | 'withdrawn'; reason: string; changed: string }
export interface Question { id: string; question: string; options: string[]; labels: string[]; /** MOCK: the check finding this question comes from; while the outline is drafted it appears when that finding is left for the user. */ finding?: string }
export interface Page {
  created: string; about: string; due: { value: string; source: string; doc: string; set_on: string }; parts: Part[];
  whole: Item[]; whole_criteria: Item[]; sending: Item[]; left_out: Item[]; no_response: Item[]; not_criteria: Item[]; not_placed: Item[];
  conflicts: Conflict[]; counts: { items: number };
}

export const page = raw as unknown as Page;

/** Where an item sits, in one word, for the bar, the tree and the table. */
export type Place = 'parts' | 'whole' | 'sending' | 'left' | 'none' | 'notplaced' | 'c-parts' | 'c-whole' | 'c-not';
export const PLACE_NAME: Record<Place, string> = {
  parts: 'In parts', whole: 'Whole response', sending: 'Sending', left: 'Left out', none: 'Needs no response', notplaced: 'Not placed',
  'c-parts': 'Scored in parts', 'c-whole': 'Scored across the whole response', 'c-not': 'Not a criterion',
};

export interface Entry { item: Item; place: Place; main: string; also: string[] }

/** Every item by label, one entry each, from its main record. */
export const index = new Map<string, Entry>();
const add = (items: Item[], place: Place) => {
  for (const item of items) {
    const was = index.get(item.label);
    if (was && was.place !== 'c-parts') continue;
    index.set(item.label, { item, place, main: place === 'parts' ? item.main : place === 'whole' ? 'whole' : '', also: [] });
  }
};
for (const p of page.parts) add(p.items, 'parts');
add(page.whole, 'whole'); add(page.sending, 'sending'); add(page.left_out, 'left'); add(page.no_response, 'none'); add(page.not_placed, 'notplaced');
for (const p of page.parts) add(p.criteria, 'c-parts');
add(page.whole_criteria, 'c-whole'); add(page.not_criteria, 'c-not');
for (const e of index.values()) e.also = e.item.places.filter((k) => k !== e.main);
/** An item mentioned in a part but answered elsewhere also has a record in `also`; its places come from there. */
for (const p of page.parts) for (const a of p.also) {
  const e = index.get(a.label);
  if (e) e.also = Array.from(new Set([...e.also, p.key]));
}

export const partByKey = (k: string) => page.parts.find((p) => p.key === k);
export const placeTitle = (k: string) => (k === 'whole' ? 'Whole response' : cleanTitle(partByKey(k)?.title ?? k));
export const typeName = (l: Item['list']) => (l === 'gate' ? 'Pass/fail' : l === 'criterion' ? 'Criterion' : 'Requirement');
export const typeChar = (l: Item['list']) => (l === 'gate' ? 'G' : l === 'criterion' ? 'C' : 'R');
/** A short text: the first sentence or about 110 characters. */
export const short = (t: string, n = 110) => (t.length <= n ? t : `${t.slice(0, n).replace(/\s+\S*$/, '')}…`);

/** The status of one item in one word for the table and the filter. */
export type Status = 'answered' | 'whole' | 'sending' | 'left out' | 'no response' | 'not a criterion' | 'scored' | 'not placed';
export function statusOf(e: Entry): Status {
  switch (e.place) {
    case 'parts': return 'answered'; case 'whole': return 'whole'; case 'sending': return 'sending'; case 'left': return 'left out';
    case 'none': return 'no response'; case 'notplaced': return 'not placed'; case 'c-not': return 'not a criterion';
    default: return 'scored';
  }
}

/** The counts of the "where every item went" bar. */
const count = (p: Place) => Array.from(index.values()).filter((e) => e.place === p).length;
export const COUNTS = {
  parts: count('parts'), whole: count('whole'), sending: count('sending'), left: count('left'), none: count('none'), notplaced: count('notplaced'),
  cParts: count('c-parts'), cWhole: count('c-whole'), cNot: count('c-not'),
};
export const ITEM_TOTAL = COUNTS.parts + COUNTS.whole + COUNTS.sending + COUNTS.left + COUNTS.none + COUNTS.notplaced;
export const CRIT_TOTAL = COUNTS.cParts + COUNTS.cWhole + COUNTS.cNot;

/** The conflicts that touch an item or a part. */
export const conflictsOf = (label: string) => page.conflicts.filter((c) => c.labels.includes(label));
export const conflictsOfPart = (key: string) => page.conflicts.filter((c) => c.parts.includes(key));
export const conflictById = (id: string) => page.conflicts.find((c) => c.id === id);

/** The labels of a part's items a must-show point covers, and those no point covers. */
export function coverage(p: Part) {
  const covered = new Set(p.plan.must_show.flatMap((m) => m.labels));
  const answered = p.items.map((i) => i.label);
  const inPoint = answered.filter((l) => covered.has(l));
  return { covered, inPoint, missing: p.items.filter((i) => !covered.has(i.label)) };
}

/** A must-show text without its trailing "(R1, R2)", which the chips under it say. */
export function pointText(m: Point): string {
  const t = m.text.trim();
  const at = t.lastIndexOf(' (');
  if (at > 0 && t.endsWith(')')) {
    const inside = t.slice(at + 2, -1).split(/,\s*/);
    if (inside.every((l) => m.labels.includes(l))) return t.slice(0, at);
  }
  return t;
}

/** A part title for display: no trailing "." or ":". */
export const cleanTitle = (t: string) => t.trim().replace(/[\s.:]+$/, '');
/** The number of a section among the sections, in order (1, 2, 3...). Forms and attachments have none. */
export const sectionNo = (key: string) => {
  const secs = page.parts.filter((p) => p.kind === 'section');
  const i = secs.findIndex((p) => p.key === key);
  return i < 0 ? 0 : i + 1;
};

export const KIND_NAME = { section: 'Section', form: 'Form', attachment: 'Attachment' } as const;
export const KIND_PLURAL = { section: 'Sections', form: 'Forms', attachment: 'Attachments' } as const;

/* MOCK ADDITIONS: the capture has no questions and no instructions. These are made up for the concept. */
export const MOCK_QUESTIONS: Question[] = [
  { id: 'mq1', question: 'The RFP asks for key staff (R154) but does not say how many. Where should the staff table go?', options: ['Project management (S15)', 'Support and training (S16)', 'In both parts'], labels: ['R154'] },
  { id: 'mq2', question: 'The Workforce Diversity form (R15) is "required" in one place and "recommended" in another. Should it be listed under Packaging and sending?', options: ['Yes, list it', 'No, keep it in its part', 'Ask the buyer first'], labels: ['R15', 'R35'] },
  { id: 'mq3', finding: 'M1', question: `${cleanTitle(partByKey('S9')!.title)} and ${cleanTitle(partByKey('S10')!.title)} look like the same thing, but the assistant is not certain. Should they be one part?`, options: ['Keep two parts', 'Merge them into one part'], labels: [...partByKey('S9')!.items.slice(0, 2).map((i) => i.label), ...partByKey('S10')!.items.slice(0, 2).map((i) => i.label)] },
];
export const MOCK_INSTRUCTIONS: Instruction[] = [
  { id: 'I1', words: 'Show the pass/fail points first in the Response Template', state: 'applied', reason: '', changed: 'Moved the two pass/fail points (G9, G10) to the top of the must-show list in S17.' },
  { id: 'I2', words: 'Merge the two staffing parts into one', state: 'not_applied', reason: 'there is no part that only covers staffing: S15 and S16 answer different items and have different jobs', changed: '' },
];

/** One entry of a sub-section: an item the part answers, or one it only mentions (`also`). */
export interface SubEntry { item: Item; also: boolean }
/** A sub-section of a split part, numbered under the part ("3.1"), with the items it holds (criteria are never in one). */
export interface Sub { i: number; id: string; no: string; title: string; proposed: boolean; entries: SubEntry[]; n: number }
/** The shape of a split part: items for the whole part, one block per sub-section, and its own items that are in neither. */
export interface Split { subs: Sub[]; whole: SubEntry[]; rest: Item[]; placed: Set<string> }

/** A sub-section title for display: the buyer's own numbering ("7.1.") is dropped; the part number leads instead. */
const subTitle = (t: string) => t.trim().replace(/^\d+(\.\d+)*\.?\s+/, '');

/** The split of a part, or null when it is not split. `items` and `also` default to the part's own (the drafting replay passes what has arrived). */
export function splitOf(p: Part, items: Item[] = p.items, also: Item[] = p.also): Split | null {
  const sp = p.plan.split;
  if (!sp.subsections.length) return null;
  const by = new Map<string, SubEntry>();
  for (const i of items) by.set(i.label, { item: i, also: false });
  for (const a of also) if (!by.has(a.label)) by.set(a.label, { item: a, also: true });
  const pick = (labels: string[]) => labels.map((l) => by.get(l)).filter((e): e is SubEntry => !!e && e.item.list !== 'criterion');
  const prefix = String(sectionNo(p.key) || p.key);
  const subs = sp.subsections.map((x, i) => { const entries = pick(x.labels); return { i, id: `sub-${p.key}-${i}`, no: `${prefix}.${i + 1}`, title: subTitle(x.title), proposed: x.proposed, entries, n: entries.length }; });
  const whole = pick(sp.at_part_level);
  const placed = new Set([...subs.flatMap((x) => x.entries), ...whole].map((e) => e.item.label));
  return { subs, whole, rest: items.filter((i) => !placed.has(i.label) && i.list !== 'criterion'), placed };
}
