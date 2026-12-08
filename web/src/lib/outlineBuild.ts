// The outline as it is being built: the outline tool's `outline_build` events folded into a draft the outline page draws while the
// chat turn runs. The events and their shapes are fixed by the build contract; a kind not known here is ignored.
import type { OutlinePlan } from '../api/types';

/** How many of each the buyer asks for, counted after gathering. */
export interface BuildCounts { requirements: number; gates: number; criteria: number; rules: number }

/** A part of the response: `group` is its volume's title or "", `added` says it is not one of the buyer's parts. */
export interface BuildPart { key: string; title: string; group: string; added: boolean; purpose: string }

/** Where an item sits outside the parts, or "part" for an item a part answers in full (`main`). */
export type BuildWhere = 'part' | 'whole' | 'left_out' | 'no_response' | 'sending' | 'not_criteria' | 'not_placed';

export interface BuildItem { label: string; text: string; list: 'requirement' | 'gate' | 'criterion'; main: string; also: string[]; where: BuildWhere }

export type FindingState = 'open' | 'fixed' | 'question' | 'left' | 'not_settled';

/** A thing the check found, and what was done about it so far. */
export interface BuildFinding { id: string; text: string; state: FindingState; did: string[] }

export type BuildEvent =
  | { kind: 'read'; counts: BuildCounts }
  | { kind: 'prescribed'; titles: string[] }
  | { kind: 'parts'; parts: BuildPart[] }
  | { kind: 'items'; items: BuildItem[] }
  | ({ kind: 'finding' } & BuildFinding)
  | { kind: 'written'; part: string; plan: OutlinePlan };

export interface OutlineDraft {
  /** Null until the buyer's documents are read. */
  counts: BuildCounts | null;
  /** The buyer's own parts, in the buyer's order; null until said (an empty list: the buyer sets out none). */
  prescribed: string[] | null;
  /** The response's parts, in order, as the latest `parts` event gave them. */
  parts: BuildPart[];
  /** Every item placed so far, the latest moved last. */
  items: BuildItem[];
  findings: BuildFinding[];
  /** The plans of the parts written so far, by part key. */
  written: Record<string, OutlinePlan>;
  /** What the latest event changed: the labels of the items that arrived or moved, the keys of the parts that are new, changed or written. */
  changed: { items: string[]; parts: string[] };
}

export const emptyDraft = (): OutlineDraft => ({ counts: null, prescribed: null, parts: [], items: [], findings: [], written: {}, changed: { items: [], parts: [] } });

const KINDS = new Set(['read', 'prescribed', 'parts', 'items', 'finding', 'written']);

/** Whether the web knows the event's kind; any other is ignored. */
export const knownBuildEvent = (e: { kind: string }): e is BuildEvent => KINDS.has(e.kind);

const samePlace = (a: BuildItem, b: BuildItem): boolean => a.where === b.where && a.main === b.main && a.also.join('\n') === b.also.join('\n');
const samePart = (a: BuildPart, b: BuildPart): boolean => a.title === b.title && a.group === b.group && a.added === b.added && a.purpose === b.purpose;

/** Items upserted by label: one that is new or moved goes to the end (so the newest is last where it now sits); one whose words only
 *  changed keeps its place. */
function withItems(d: OutlineDraft, incoming: BuildItem[]): OutlineDraft {
  let items = d.items;
  const changed: string[] = [];
  for (const x of incoming) {
    const old = items.find((y) => y.label === x.label);
    if (old && samePlace(old, x)) { items = items.map((y) => (y.label === x.label ? x : y)); continue; }
    items = [...items.filter((y) => y.label !== x.label), x];
    changed.push(x.label);
  }
  return { ...d, items, changed: { items: changed, parts: [] } };
}

/** The draft after one event; the same draft for a kind it does not know. */
export function applyBuild(d: OutlineDraft, e: { kind: string }): OutlineDraft {
  if (!knownBuildEvent(e)) return d;
  const none = { items: [], parts: [] };
  switch (e.kind) {
    case 'read': return { ...d, counts: e.counts, changed: none };
    case 'prescribed': return { ...d, prescribed: e.titles, changed: none };
    case 'parts': {
      const parts = e.parts.filter((p) => { const old = d.parts.find((o) => o.key === p.key); return !old || !samePart(old, p); }).map((p) => p.key);
      return { ...d, parts: e.parts, changed: { items: [], parts } };
    }
    case 'items': return withItems(d, e.items);
    case 'finding': {
      const f: BuildFinding = { id: e.id, text: e.text, state: e.state, did: e.did };
      const findings = d.findings.some((x) => x.id === f.id) ? d.findings.map((x) => (x.id === f.id ? f : x)) : [...d.findings, f];
      return { ...d, findings, changed: none };
    }
    case 'written': return { ...d, written: { ...d.written, [e.part]: e.plan }, changed: { items: [], parts: [e.part] } };
  }
}

/** "198 requirements · 10 pass/fail conditions · 32 scoring criteria · 34 rules on submission and layout". */
export function countsLine(c: BuildCounts): string {
  const n = (k: number, one: string, many: string) => `${k} ${k === 1 ? one : many}`;
  return [n(c.requirements, 'requirement', 'requirements'), n(c.gates, 'pass/fail condition', 'pass/fail conditions'),
    n(c.criteria, 'scoring criterion', 'scoring criteria'), n(c.rules, 'rule on submission and layout', 'rules on submission and layout')].join(' · ');
}

/** The buyer's titles that no part has exactly, and how many parts were added (not the buyer's). */
export function compareParts(prescribed: string[], parts: BuildPart[]): { missing: string[]; added: number } {
  const titles = new Set(parts.map((p) => p.title));
  return { missing: prescribed.filter((t) => !titles.has(t)), added: parts.filter((p) => p.added).length };
}

/** A part with the items it answers in full and the items it only mentions, each in the order they came, and its plan once written. */
export interface DraftPart { part: BuildPart; main: BuildItem[]; also: BuildItem[]; plan: OutlinePlan | null }

export function draftParts(d: OutlineDraft): DraftPart[] {
  return d.parts.map((part) => ({
    part,
    main: d.items.filter((x) => x.where === 'part' && x.main === part.key),
    also: d.items.filter((x) => x.also.includes(part.key)),
    plan: d.written[part.key] ?? null,
  }));
}

/** The places outside the parts, in the order the page shows them. */
export const OUTSIDE: { where: Exclude<BuildWhere, 'part'>; title: string }[] = [
  { where: 'whole', title: 'The whole response' },
  { where: 'left_out', title: 'Left out' },
  { where: 'no_response', title: 'Needs no response' },
  { where: 'sending', title: 'Packaging and sending' },
  { where: 'not_criteria', title: 'Not scoring criteria' },
  { where: 'not_placed', title: 'Not placed yet' },
];

/** The items of each place outside the parts. An item whose part is gone (a fix removed or merged it) waits under "not placed" until its
 *  next placement arrives. */
export function outsideItems(d: OutlineDraft): Record<Exclude<BuildWhere, 'part'>, BuildItem[]> {
  const keys = new Set(d.parts.map((p) => p.key));
  const out: Record<Exclude<BuildWhere, 'part'>, BuildItem[]> = { whole: [], left_out: [], no_response: [], sending: [], not_criteria: [], not_placed: [] };
  for (const x of d.items) {
    if (x.where !== 'part') out[x.where].push(x);
    else if (!keys.has(x.main)) out.not_placed.push(x);
  }
  return out;
}

const STATE_WORDS: Record<FindingState, string> = { open: 'Open', fixed: 'Fixed', question: 'Question for you', left: 'Left', not_settled: 'Not settled' };

/** A finding's state in words; an unknown state is shown as it came. */
export const findingState = (s: string): string => STATE_WORDS[s as FindingState] ?? s;

/** The findings with the open ones first, each group in the order found. */
export const findingsInOrder = (fs: BuildFinding[]): BuildFinding[] => [...fs.filter((f) => f.state === 'open'), ...fs.filter((f) => f.state !== 'open')];

/** "12 answered here · 3 mentioned"; "Nothing placed yet" for a part with neither. */
export function partCounts(main: number, also: number): string {
  const said = [main ? `${main} answered here` : '', also ? `${also} mentioned` : ''].filter(Boolean);
  return said.length ? said.join(' · ') : 'Nothing placed yet';
}
