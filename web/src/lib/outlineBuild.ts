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

/** Where a finding is in its telling: found (what is wrong), fixing (what is being done), fixed, or not settled by me (asking you, or
 *  could not settle). */
export type Stage = 'found' | 'fixing' | 'fixed' | 'asking' | 'unsettled';

/** One thing said about a finding: its stage and the words (the finding's text, or the latest thing done). */
export interface Beat { stage: Stage; text: string }

/** A thing the check found, and what was done about it so far. `parts` are the keys of the parts it names; `beats` are what was said
 *  about it, in order (the history kept so each beat stays visible); `at` is the event it last changed on. */
export interface BuildFinding { id: string; text: string; state: FindingState; did: string[]; parts: string[]; beats: Beat[]; at: number }

export type BuildEvent =
  | { kind: 'read'; counts: BuildCounts }
  | { kind: 'prescribed'; titles: string[] }
  | { kind: 'parts'; parts: BuildPart[] }
  | { kind: 'items'; items: BuildItem[] }
  | { kind: 'finding'; id: string; text: string; state: FindingState; did: string[]; parts?: string[] }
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
  /** The number of events folded so far. */
  seq: number;
  /** What the latest event changed: the labels of the items that arrived or moved, the keys of the parts that are new, changed or written. */
  changed: { items: string[]; parts: string[] };
}

export const emptyDraft = (): OutlineDraft => ({ counts: null, prescribed: null, parts: [], items: [], findings: [], written: {}, seq: 0, changed: { items: [], parts: [] } });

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

/** The stage a finding's state and what was done so far put it in. */
export function stageOf(state: FindingState, did: string[]): Stage {
  if (state === 'fixed') return 'fixed';
  if (state === 'question' || state === 'left') return 'asking';
  if (state === 'not_settled') return 'unsettled';
  return did.length ? 'fixing' : 'found';
}

/** The beats of a finding with its latest event told: a finding first met past "found" is told from "found" first, and a beat that says
 *  what the last one did is not added again. */
function withBeat(beats: Beat[], e: { text: string; state: FindingState; did: string[] }): Beat[] {
  const stage = stageOf(e.state, e.did);
  const last = e.did[e.did.length - 1] ?? e.text;
  const next: Beat = { stage, text: stage === 'fixing' || stage === 'fixed' ? last : e.text };
  const out = beats.length || stage === 'found' ? beats : [{ stage: 'found' as const, text: e.text }];
  const was = out[out.length - 1];
  return was && was.stage === next.stage && was.text === next.text ? out : [...out, next];
}

/** The draft after one event; the same draft for a kind it does not know. */
export function applyBuild(d0: OutlineDraft, e: { kind: string }): OutlineDraft {
  if (!knownBuildEvent(e)) return d0;
  const d = { ...d0, seq: d0.seq + 1 };
  const none = { items: [], parts: [] };
  switch (e.kind) {
    case 'read': return { ...d, counts: e.counts, changed: none };
    case 'prescribed': return { ...d, prescribed: e.titles, changed: none };
    case 'parts': return withParts(d, e.parts);
    case 'items': return withItems(d, e.items);
    case 'finding': return withFinding(d, e);
    case 'written': return { ...d, written: { ...d.written, [e.part]: e.plan }, changed: { items: [], parts: [e.part] } };
  }
}

/** The parts as the latest `parts` event gave them, marking the ones that are new or changed. */
function withParts(d: OutlineDraft, incoming: BuildPart[]): OutlineDraft {
  const parts = incoming.filter((p) => { const old = d.parts.find((o) => o.key === p.key); return !old || !samePart(old, p); }).map((p) => p.key);
  return { ...d, parts: incoming, changed: { items: [], parts } };
}

/** A finding upserted by id, with what was said about it told once more. */
function withFinding(d: OutlineDraft, e: Extract<BuildEvent, { kind: 'finding' }>): OutlineDraft {
  const old = d.findings.find((x) => x.id === e.id);
  const f: BuildFinding = { id: e.id, text: e.text, state: e.state, did: e.did, parts: e.parts ?? [], beats: withBeat(old?.beats ?? [], e), at: d.seq };
  const findings = old ? d.findings.map((x) => (x.id === f.id ? f : x)) : [...d.findings, f];
  return { ...d, findings, changed: { items: [], parts: [] } };
}

/** "198 requirements · 10 pass/fail conditions · 32 scoring criteria · 34 rules on submission and layout". */
export function countsLine(c: BuildCounts): string {
  const n = (k: number, one: string, many: string) => `${k} ${k === 1 ? one : many}`;
  return [n(c.requirements, 'requirement', 'requirements'), n(c.gates, 'pass/fail condition', 'pass/fail conditions'),
    n(c.criteria, 'scoring criterion', 'scoring criteria'), n(c.rules, 'rule on submission and layout', 'rules on submission and layout')].join(' · ');
}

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

/** What each stage is called on the page. */
export const BEAT_NAME: Record<Stage, string> = { found: 'Found', fixing: 'Fixing', fixed: 'Fixed', asking: 'Not sure \u2014 asking you', unsettled: 'Not settled' };

/** A beat in the assistant's own words: what is wrong as it is, what is being done after "I'm fixing this", the result after "Fixed". */
export function beatLine(b: Beat): string {
  if (b.stage === 'fixing') return `I'm fixing this: ${b.text}`;
  if (b.stage === 'fixed') return `Fixed: ${b.text}`;
  return b.text;
}

/** The finding being fixed now: the open one that changed last. */
export function currentFinding(fs: BuildFinding[]): BuildFinding | undefined {
  return fs.filter((f) => f.state === 'open').sort((a, b) => b.at - a.at)[0];
}

/** The latest beat of a finding. */
export const lastBeat = (f: BuildFinding): Beat => f.beats[f.beats.length - 1] ?? { stage: stageOf(f.state, f.did), text: f.text };
