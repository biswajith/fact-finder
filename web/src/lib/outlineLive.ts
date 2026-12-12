// What the outline page draws from: the stored outline with each part carrying where it is in a run. The page reads only this, so the
// live drafting feeds the same page: with no run every part is ready, and a run changes the parts' states and adds their notes. `liveFrom`
// folds the build events of a run (outlineBuild.ts) into the stored outline; it is pure, and the hook that calls it holds the timing.
import type { OutlineGroup, OutlineItem, OutlinePage, OutlinePagePart, OutlineRepairFinding } from '../api/types';
import type { BuildItem, BuildPart, OutlineDraft } from './outlineBuild';
import { outsideItems } from './outlineBuild';
import type { OutlineProgress } from './outlineProgress';

/** Where a part is in a run: nothing yet, its items being placed, or done. */
export type PartState = 'ready' | 'waiting' | 'placing';

/** A part of the stored outline and how far a run has got with it. `flash` is set while a change to it should be shown; `note` says
 *  what a run fixed in it; `fixing` is what is being fixed in it now (the open finding's words). */
export interface LivePart extends OutlinePagePart {
  state: PartState;
  flash?: boolean;
  note?: string;
  fixing?: string;
}

/** The outline as the page draws it: the stored page with its parts made live. */
export type LiveState = Omit<OutlinePage, 'parts'> & { parts: LivePart[] };

/** The stage of the run the outline tool says it is in, from the head of its latest step. */
export type Phase = '' | 'read' | 'find' | 'place' | 'check' | 'finish';

/** What a run says about itself: a full make has numbered steps, a change in words has none; `phase` is the step it is in. */
export interface RunFacts { full: boolean; phase: Phase }

const PHASES: [RegExp, Phase][] = [[/^Reading/, 'read'], [/^Finding/, 'find'], [/^Placing/, 'place'], [/^Checking/, 'check'], [/^Putting/, 'finish']]; // the outline writes no plan, so no stage says Writing or Planning

/** The run's facts from the outline tool's lines folded into steps. */
export function runFacts(p: OutlineProgress): RunFacts {
  const last = p.steps[p.steps.length - 1];
  return { full: p.steps.length > 0, phase: last ? (PHASES.find(([re]) => re.test(last.name))?.[1] ?? '') : '' };
}

/** What a finding did to a part, as the part's note says it; the notes of a part's fixed findings, each in words, joined. */
export function notesOf(findings: Pick<OutlineRepairFinding, 'state' | 'did' | 'parts'>[]): Record<string, string> {
  const said: Record<string, string[]> = {};
  for (const f of findings) {
    if (f.state !== 'fixed' || !f.did.length) continue;
    for (const k of f.parts) (said[k] ??= []).push(f.did.join('; '));
  }
  return Object.fromEntries(Object.entries(said).map(([k, v]) => [k, `Fixed while drafting: ${Array.from(new Set(v)).join(' · ')}`]));
}

/** The state of an outline with no run going: every part ready, nothing flashing, a note on each part its stored check fixed. */
export function liveFromStored(outline: OutlinePage): LiveState {
  const notes = notesOf(outline.repair?.findings ?? []);
  return { ...outline, parts: outline.parts.map((p) => ({ ...p, state: 'ready' as const, ...(notes[p.key] ? { note: notes[p.key] } : {}) })) };
}

/** The page of an outline not made yet, for a run that makes one to fill. */
export function emptyPage(): OutlinePage {
  return {
    about: '', answerable: false, answers: [], conflicts: [], counts: { items: 0, left_out: 0, not_placed: 0, sending: 0, whole: 0 }, created: '', due: null, editable: '',
    groups: [], id: '', instructions: [], left_out: [], no_response: [], not_criteria: [], not_placed: [], parts: [], questions: [],
    owners: { sending: '', whole: '' }, planning: { no_owner: 0, no_reviewer: 0, with_budget: 0, with_due: 0 },
    repair: { findings: [], moved_items: 0, parts_after: 0, parts_before: 0 }, sending: [], stale: false, version: 0, whole: [], whole_criteria: [],
  };
}

/** What kind of part a part the web has not seen stored is, by its title: the draft says no kind. */
function kindOf(title: string): string {
  if (/^forms?\b/i.test(title)) return 'form';
  if (/^(attachment|appendix|annex)\b/i.test(title)) return 'attachment';
  return 'section';
}

const sameSet = (a: string[], b: string[]): boolean => a.length === b.length && [...a].sort().join('\n') === [...b].sort().join('\n');

/** An item as the page draws it: the stored one when the label is stored (it knows its facts and its reason), else one made of the event. */
function itemOf(x: BuildItem, stored: Map<string, OutlineItem>): OutlineItem {
  const was = stored.get(x.label);
  const places = x.where === 'part' ? [x.main, ...x.also] : [];
  return {
    conflicts: [], fact_ids: [], heading: '', nothing_to_write: false, reason: '', same_as: '', say: '', status: '', ...was,
    label: x.label, text: x.text, list: x.list, main: x.main, places,
  };
}

function skeleton(p: BuildPart, group: string): OutlinePagePart {
  return {
    key: p.key, title: p.title, kind: kindOf(p.title), proposed: p.added, limit: '', group, purpose: p.purpose, buyer_words: '', returned_as: [], tables: [],
    items: [], also: [], criteria: [], plan: null, plan_faults: [], guidance: [],
    budget: '', due: '', owner: '', owner_is_reviewer: false, reviewer: '', status: 'Not started',
  };
}

/** The findings notes and the fixing marks come from: a full make tells its own; a change in words adds to what the stored check settled. */
function findingsOf(stored: OutlinePage, draft: OutlineDraft, full: boolean): Pick<OutlineRepairFinding, 'id' | 'state' | 'did' | 'parts'>[] {
  const own = draft.findings.map((f) => ({ id: f.id, state: f.state as string, did: f.did, parts: f.parts }));
  if (full) return own;
  const ids = new Set(own.map((f) => f.id));
  return [...(stored.repair?.findings ?? []).filter((f) => !ids.has(f.id)), ...own];
}

/** The page a run is drawing: the stored outline (or an empty page) with the parts and the items the run has placed so far.
 *  In a full make the page shows no part until the run names them (the outline being replaced is not shown). A part the run has not got
 *  to is `waiting`; one with items arriving is `placing`, and all are `ready` when the outline is put together. A section keeps the
 *  planning fields of the stored section of the same title. In a change in words (the run says no steps) the stored outline is shown,
 *  and a part the change did not touch stays `ready`, readable as it was. */
export function liveFrom(stored: OutlinePage | null, draft: OutlineDraft | null, run: RunFacts = { full: false, phase: '' }): LiveState {
  const base = stored ?? emptyPage();
  if (!draft || draft.parts.length === 0) return run.full ? blanked(base) : liveFromStored(base);
  // A full make replaces the outline: the old parts and lists are not shown, the items it places fill the lists.
  return liveDraft(base, run.full ? blanked(base) : base, draft, run);
}

/** The page of a draft that has named its parts: `shown` is what the page keeps of the stored outline, `base` where facts and old parts are read. */
function liveDraft(base: OutlinePage, shown: OutlinePage, draft: OutlineDraft, run: RunFacts): LiveState {
  const storedItems = storedItemsOf(base);
  const groups = groupsOf(base, draft);
  const fixing: Record<string, string> = {};
  for (const f of draft.findings) if (f.state === 'open') for (const k of f.parts) fixing[k] ??= f.text;
  const ctx: PartCtx = {
    was: new Map(base.parts.map((p) => [p.key, p])), byTitle: new Map(base.parts.map((p) => [p.title, p])), storedItems,
    groupKey: (title) => groups.find((g) => g.title === title)?.key ?? '', run, draft, notes: notesOf(findingsOf(base, draft, run.full)), fixing,
  };
  return { ...shown, ...listsOf(draft, storedItems), parts: draft.parts.map((bp) => livePart(bp, ctx)), groups, questions: run.full ? [] : base.questions };
}

/** Every item of the stored page by label: the parts' items, criteria and mentions, and the lists outside the parts. */
function storedItemsOf(base: OutlinePage): Map<string, OutlineItem> {
  const out = new Map<string, OutlineItem>();
  const add = (xs: OutlineItem[]) => xs.forEach((x) => out.set(x.label, x));
  base.parts.forEach((p) => { add(p.items); add(p.criteria); add(p.also); });
  [base.whole, base.whole_criteria, base.left_out, base.no_response, base.not_criteria, base.not_placed, base.sending].forEach(add);
  base.groups.forEach((g) => add(g.rules));
  return out;
}

/** The volumes of the draft with their parts; a volume the stored page has keeps its key and its rules. */
function groupsOf(base: OutlinePage, draft: OutlineDraft): OutlineGroup[] {
  const titles = Array.from(new Set(draft.parts.map((p) => p.group).filter(Boolean)));
  return titles.map((title) => {
    const old = base.groups.find((g) => g.title === title);
    return { key: old?.key ?? `v:${title}`, title, parts: draft.parts.filter((p) => p.group === title).map((p) => p.key), rules: old?.rules ?? [] };
  });
}

/** The stored page with its parts and the lists outside them emptied: what a full make shows before it has placed anything. */
function blanked(base: OutlinePage): LiveState {
  return {
    ...base, parts: [], groups: [], whole: [], whole_criteria: [], sending: [], left_out: [], no_response: [], not_criteria: [], not_placed: [], questions: [],
    counts: { items: 0, left_out: 0, not_placed: 0, sending: 0, whole: 0 },
  };
}

/** What making one part live needs to know. */
interface PartCtx {
  was: Map<string, OutlinePagePart>;
  /** The stored parts by title: a section of the same title keeps the planning fields set on it. */
  byTitle: Map<string, OutlinePagePart>;
  storedItems: Map<string, OutlineItem>;
  groupKey: (title: string) => string;
  run: RunFacts;
  draft: OutlineDraft;
  notes: Record<string, string>;
  fixing: Record<string, string>;
}

/** The items a part answers in full, the criteria it scores, and the ones it only mentions, as the draft has them. */
function placedIn(key: string, c: PartCtx): { items: OutlineItem[]; crit: OutlineItem[]; also: OutlineItem[] } {
  const here = c.draft.items.filter((x) => x.where === 'part' && x.main === key).map((x) => itemOf(x, c.storedItems));
  return {
    items: here.filter((x) => x.list !== 'criterion'), crit: here.filter((x) => x.list === 'criterion'),
    also: c.draft.items.filter((x) => x.where === 'part' && x.also.includes(key)).map((x) => itemOf(x, c.storedItems)),
  };
}

/** Whether the run changed a part from how it was stored: it is new, retitled, has other items, or something is being fixed in it. */
function changed(old: OutlinePagePart | undefined, title: string, p: { items: OutlineItem[]; also: OutlineItem[] }, fixing: boolean): boolean {
  const labels = (xs: OutlineItem[]) => xs.map((x) => x.label);
  return !old || fixing || old.title !== title || !sameSet(labels(p.items), labels(old.items)) || !sameSet(labels(p.also), labels(old.also));
}

/** The planning fields of a part: those of the stored section of the same title (as the outline keeps them when it is made again);
 *  in a change in words, those of the stored part of the same key. */
function planningOf(bp: BuildPart, old: OutlinePagePart | undefined, c: PartCtx): Pick<OutlinePagePart, 'budget' | 'due' | 'owner' | 'reviewer' | 'status' | 'owner_is_reviewer'> {
  const from = c.byTitle.get(bp.title) ?? (c.run.full ? undefined : old) ?? skeleton(bp, '');
  return { budget: from.budget, due: from.due, owner: from.owner, reviewer: from.reviewer, status: from.status, owner_is_reviewer: from.owner_is_reviewer };
}

/** The part as the draft names it: the stored part (or a new one) with the draft's title, purpose, volume and items. */
function merged(bp: BuildPart, old: OutlinePagePart | undefined, group: string, placed: ReturnType<typeof placedIn>, c: PartCtx): OutlinePagePart {
  const crit = placed.crit.length || !old ? placed.crit : old.criteria;
  return {
    ...(old ?? skeleton(bp, group)), title: bp.title, proposed: bp.added, purpose: bp.purpose || old?.purpose || '', group, items: placed.items, also: placed.also, criteria: crit,
    ...planningOf(bp, old, c),
  };
}

/** One part of the draft: the stored part (or a new one) with the draft's items, where it is in the run, and what is fixed in it. */
function livePart(bp: BuildPart, c: PartCtx): LivePart {
  const old = c.was.get(bp.key);
  const placed = placedIn(bp.key, c);
  const part = merged(bp, old, c.groupKey(bp.group), placed, c);
  const fix = c.fixing[bp.key];
  const touched = changed(old, bp.title, placed, fix !== undefined);
  const state = stateOf(c.run, touched, placed.items.length > 0);
  const plan = c.run.full || touched ? null : old?.plan ?? null;
  return { ...part, plan, state, note: c.notes[bp.key], fixing: fix };
}

function stateOf(run: RunFacts, touched: boolean, placed: boolean): PartState {
  if (!run.full) return touched ? 'placing' : 'ready';
  if (run.phase === 'finish') return 'ready';
  return (run.phase === 'place' || run.phase === 'check') && placed ? 'placing' : 'waiting';
}

/** The lists outside the parts, from the draft's items once it has any (a part that vanished leaves its items "not placed"), else as stored. */
function listsOf(d: OutlineDraft, stored: Map<string, OutlineItem>): Partial<OutlinePage> {
  if (d.items.length === 0) return {};
  const out = outsideItems(d);
  const words = (xs: BuildItem[], criterion: boolean) => xs.filter((x) => (x.list === 'criterion') === criterion).map((x) => itemOf(x, stored));
  const counted = d.items.filter((x) => x.list !== 'criterion').length;
  return {
    whole: words(out.whole, false), whole_criteria: words(out.whole, true), left_out: words(out.left_out, false), no_response: words(out.no_response, false),
    sending: words(out.sending, false), not_criteria: words(out.not_criteria, true).concat(words(out.not_criteria, false)), not_placed: words(out.not_placed, false).concat(words(out.not_placed, true)),
    counts: { items: counted, left_out: out.left_out.length, not_placed: out.not_placed.length, sending: out.sending.length, whole: out.whole.filter((x) => x.list !== 'criterion').length },
  };
}

/** The keys of the parts that are new, whose number of items changed, or that became ready, between two states: what the page marks as it arrives. */
export function countChanges(prev: LiveState | null, next: LiveState): string[] {
  if (!prev) return [];
  const before = new Map(prev.parts.map((p) => [p.key, p]));
  return next.parts.filter((p) => {
    const b = before.get(p.key);
    return b === undefined || b.items.length !== p.items.length || (b.state !== 'ready' && p.state === 'ready');
  }).map((p) => p.key);
}

/** A line cut at the titles of the parts it names: each piece is words, or a part's title with its key. The longest title is taken first. */
export function withPartLinks(text: string, parts: { key: string; title: string }[]): (string | { key: string; title: string })[] {
  const titles = [...parts].filter((p) => p.title).sort((a, b) => b.title.length - a.title.length);
  const out: (string | { key: string; title: string })[] = [];
  let rest = text;
  while (rest) {
    let at = -1;
    let hit: { key: string; title: string } | undefined;
    for (const p of titles) {
      const i = rest.indexOf(p.title);
      if (i >= 0 && (at < 0 || i < at)) { at = i; hit = p; }
    }
    if (!hit) { out.push(rest); break; }
    if (at > 0) out.push(rest.slice(0, at));
    out.push(hit);
    rest = rest.slice(at + hit.title.length);
  }
  return out;
}

/** The state with the parts of these keys marked to flash. */
export function withFlash(o: LiveState, keys: readonly string[]): LiveState {
  return keys.length === 0 ? o : { ...o, parts: o.parts.map((p) => (keys.includes(p.key) ? { ...p, flash: true } : p)) };
}
