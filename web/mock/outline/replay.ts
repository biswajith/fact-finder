/** MOCK ONLY. A scripted replay of how the real app draws the outline while it is made.
 *  It sends exactly the kinds the real build sends (src/fact_extractor/outline/building.py): progress lines (the numbered steps and the
 *  lines under them), then `read`, `prescribed`, `parts`, `items` (upserted by label), `finding` (upserted by id) and `written`;
 *  the end is the assistant's reply. The data is the real Durham outline (data/durham/outline-page.json).
 *  The reducer is pure: the page can run it twice (React StrictMode) and get the same result. */
import { ITEM_TOTAL, cleanTitle, index, page, partByKey, type Entry, type Item, type Part } from './data';

export type Where = 'part' | 'whole' | 'sending' | 'left_out' | 'no_response' | 'not_criteria';
export interface BItem { label: string; text: string; list: Item['list']; main: string; also: string[]; where: Where }
export interface PartRef { key: string; title: string; kind: Part['kind']; proposed: boolean }
export type FState = 'open' | 'fixed' | 'question' | 'left' | 'not_settled';
/** The three beats of a fix, as the assistant tells them: what is wrong, what it is doing, what changed (or that it asks you). */
export type Stage = 'found' | 'fixing' | 'fixed' | 'asking';
export interface Beat { stage: Stage; text: string; seq: number }
export interface Finding { id: string; text: string; state: FState; what: string; beats: Beat[] }
export interface ReadCounts { requirements: number; gates: number; criteria: number; rules: number }

export type BuildEvent =
  | { kind: 'line'; text: string }
  | { kind: 'read'; counts: ReadCounts }
  | { kind: 'prescribed'; titles: string[] }
  | { kind: 'parts'; parts: PartRef[] }
  | { kind: 'items'; items: BItem[] }
  | { kind: 'finding'; id: string; text: string; state: FState; what: string; stage: Stage; say: string }
  | { kind: 'written'; part: string; plan: Part['plan'] }
  | { kind: 'done'; reply: string };
export interface Timed { at: number; ev: BuildEvent }

export type Phase = 'idle' | 'read' | 'find' | 'place' | 'plan' | 'check';
export interface Step { k: number; n: number; name: string; lines: string[] }
export interface LiveState {
  /** idle: the stored outline is shown; empty: cleared, nothing yet; running: drafting; done: finished, the stored outline is shown again. */
  status: 'idle' | 'empty' | 'running' | 'done';
  mode: 'full' | 'partial';
  phase: Phase;
  steps: Step[];
  read: ReadCounts | null;
  prescribed: string[];
  rows: PartRef[];
  items: Record<string, BItem>;
  findings: Finding[];
  /** The finding whose latest beat is the "current line" of the drafting (until the next line of the log). */
  now: string | null;
  written: Record<string, boolean>;
  flash: Record<string, number>;
  reply: string;
  dismissed: boolean;
  seq: number;
  /** The part keys a change in words made again (partial replay). */
  touched: string[];
}

export const IDLE: LiveState = {
  status: 'idle', mode: 'full', phase: 'idle', steps: [], read: null, prescribed: [], rows: [], items: {}, findings: [], now: null, written: {}, flash: {},
  reply: '', dismissed: false, seq: 0, touched: [],
};

const STEP = /^Step (\d+) of (\d+): (.+)$/;
const PHASE_OF: [RegExp, Phase][] = [[/^Reading/, 'read'], [/^Finding/, 'find'], [/^Placing/, 'place'], [/^Planning|^Writing/, 'plan'], [/^Checking/, 'check']];
export const isCrit = (label: string) => (index.get(label)?.place ?? '').startsWith('c-');
const refOf = (p: Part): PartRef => ({ key: p.key, title: p.title, kind: p.kind, proposed: p.proposed });

/** The same part keys, one of them moved: which one. */
function movedKey(before: string[], after: string[]): string | null {
  const common = after.filter((k) => before.includes(k));
  const old = before.filter((k) => common.includes(k));
  if (old.join() === common.join()) return null;
  return common.find((k) => old.filter((x) => x !== k).join() === common.filter((x) => x !== k).join()) ?? null;
}

export function apply(ls: LiveState, ev: BuildEvent): LiveState {
  const seq = ls.seq + 1;
  const base: LiveState = { ...ls, seq, status: ls.status === 'empty' ? 'running' : ls.status };
  switch (ev.kind) {
    case 'line': {
      const m = STEP.exec(ev.text);
      if (m) {
        const name = m[3].trim();
        const phase = PHASE_OF.find(([re]) => re.test(name))?.[1] ?? ls.phase;
        return { ...base, now: null, phase, steps: [...ls.steps, { k: Number(m[1]), n: Number(m[2]), name, lines: [] }] };
      }
      const steps = ls.steps.map((s, i) => (i === ls.steps.length - 1 ? { ...s, lines: [...s.lines, ev.text] } : s));
      return { ...base, now: null, steps };
    }
    case 'read': return { ...base, read: ev.counts };
    case 'prescribed': {
      const rows = ev.titles.map((t) => page.parts.find((p) => p.title === t && !p.proposed)).filter((p): p is Part => !!p).map(refOf);
      return { ...base, prescribed: ev.titles, rows: ls.rows.length ? ls.rows : rows };
    }
    case 'parts': {
      const flash = { ...ls.flash };
      const moved = movedKey(ls.rows.map((r) => r.key), ev.parts.map((r) => r.key));
      if (moved) flash[moved] = seq;
      return { ...base, rows: ev.parts, flash };
    }
    case 'items': {
      const items = { ...ls.items };
      const flash = { ...ls.flash };
      for (const it of ev.items) {
        const was = ls.items[it.label];
        if (was && (was.where !== it.where || was.main !== it.main)) {
          if (was.where === 'part') flash[was.main] = seq;
          if (it.where === 'part') flash[it.main] = seq;
        }
        items[it.label] = it;
      }
      return { ...base, items, flash };
    }
    case 'finding': {
      const at = ls.findings.findIndex((x) => x.id === ev.id);
      const f: Finding = { id: ev.id, text: ev.text, state: ev.state, what: ev.what, beats: [...(ls.findings[at]?.beats ?? []), { stage: ev.stage, text: ev.say, seq }] };
      const flash = ev.stage === 'fixed' ? { ...ls.flash, ...Object.fromEntries((FIXES[ev.id]?.keys ?? []).map((k) => [k, seq])) } : ls.flash;
      return { ...base, now: ev.id, flash, findings: at < 0 ? [...ls.findings, f] : ls.findings.map((x, i) => (i === at ? f : x)) };
    }
    case 'written': {
      const flash = ls.mode === 'partial' ? { ...ls.flash, [ev.part]: seq } : ls.flash;
      return { ...base, written: { ...ls.written, [ev.part]: true }, flash };
    }
    case 'done': return { ...base, status: 'done', reply: ev.reply, dismissed: false, phase: 'idle', now: null };
  }
}

// ---- what is read from a state

/** Where one placed item counts, for the bars. */
export function bucket(it: BItem): 'parts' | 'whole' | 'sending' | 'left' | 'none' | 'cParts' | 'cWhole' | 'cNot' {
  if (isCrit(it.label)) return it.where === 'part' ? 'cParts' : it.where === 'whole' ? 'cWhole' : 'cNot';
  return it.where === 'part' ? 'parts' : it.where === 'whole' ? 'whole' : it.where === 'sending' ? 'sending' : it.where === 'left_out' ? 'left' : 'none';
}
export function liveCounts(ls: LiveState) {
  const c = { parts: 0, whole: 0, sending: 0, left: 0, none: 0, notplaced: 0, cParts: 0, cWhole: 0, cNot: 0 };
  for (const it of Object.values(ls.items)) c[bucket(it)]++;
  return c;
}
export const liveHas = (ls: LiveState, label: string) => !!ls.items[label];
export const itemsOf = (ls: LiveState, key: string): Item[] =>
  Object.values(ls.items).filter((x) => x.where === 'part' && x.main === key && !isCrit(x.label)).map((x) => index.get(x.label)!.item);
export const liveCountOf = (ls: LiveState, key: string) => Object.values(ls.items).filter((x) => x.where === 'part' && x.main === key && !isCrit(x.label)).length;

export type PartPhase = 'waiting' | 'placing' | 'placed' | 'writing' | 'ready';
export function partPhase(ls: LiveState, key: string): PartPhase {
  if (ls.written[key] || ls.status !== 'running') return 'ready';
  if (ls.phase === 'place') return Object.values(ls.items).some((x) => x.where === 'part' && x.main === key) ? 'placing' : 'waiting';
  if (ls.phase === 'plan' || ls.phase === 'check') return ls.rows.filter((r) => !ls.written[r.key]).slice(0, 3).some((r) => r.key === key) ? 'writing' : 'placed';
  return 'waiting';
}

/** The step the drafting is at, in the words of the nav entry. */
export function stepLine(ls: LiveState): string {
  const s = ls.steps[ls.steps.length - 1];
  return s ? `Step ${s.k} of ${s.n} · ${s.name.replace(/^Placing every item/, 'Placing items').replace(/^Planning what to write in each part/, 'Writing the plans')}` : 'Starting';
}
/** A plain-words version of a beat: part links as their titles, the Needs you link left out. */
export const plain = (t: string) => t.replace(/\{\{needs\|[^}]*\}\}/g, '').replace(/\[\[(\w+)(?:\|([^\]]+))?\]\]/g, (_m, k: string, l?: string) => l ?? cleanTitle(partByKey(k)?.title ?? k)).trim();
export const lastBeat = (f: Finding) => f.beats[f.beats.length - 1];
/** The fix that is under way on a part (found or fixing), if any. */
export const fixingOf = (ls: LiveState, key: string): Finding | undefined =>
  ls.findings.find((f) => FIXES[f.id]?.keys.includes(key) && f.state === 'open' && ['found', 'fixing'].includes(lastBeat(f)?.stage));
/** The fix that was made on a part, and the note it leaves on its brief. */
export const fixedOn = (ls: LiveState, key: string): Finding[] => ls.findings.filter((f) => f.state === 'fixed' && FIXES[f.id]?.keys.includes(key));
export const noteOf = (f: Finding, key: string) => FIXES[f.id]?.notes[key] ?? '';
export const nowBeat = (ls: LiveState): { f: Finding; b: Beat } | null => {
  const f = ls.findings.find((x) => x.id === ls.now);
  return f && lastBeat(f) ? { f, b: lastBeat(f) } : null;
};
export const BEAT_NAME: Record<Stage, string> = { found: 'Found', fixing: 'Fixing', fixed: 'Fixed', asking: 'Not sure — asking you' };
export const fixedCount = (ls: LiveState) => ls.findings.filter((f) => f.state === 'fixed').length;
export const forYouCount = (ls: LiveState) => ls.findings.filter((f) => f.state === 'left' || f.state === 'question').length;
export function madeLine(ls: LiveState): string {
  if (ls.mode === 'partial') return `Made just now · ${ls.touched.length} part${ls.touched.length === 1 ? '' : 's'} made again`;
  return `Made just now · ${fixedCount(ls)} fixed, ${forYouCount(ls)} for you`;
}

// ---- the scripts

const natural = (a: string, b: string) => (a[0] === b[0] ? parseInt(a.slice(1), 10) - parseInt(b.slice(1), 10) : 'RGC'.indexOf(a[0]) - 'RGC'.indexOf(b[0]));

function toBItem(e: Entry): BItem {
  const i = e.item;
  const base = { label: i.label, text: i.text, list: i.list };
  switch (e.place) {
    case 'parts': return { ...base, main: e.main, also: e.also, where: 'part' };
    case 'c-parts': { const ks = i.places.filter((k) => partByKey(k)); return { ...base, main: ks[0] ?? '', also: ks.slice(1), where: 'part' }; }
    case 'whole': case 'c-whole': return { ...base, main: '', also: [], where: 'whole' };
    case 'sending': return { ...base, main: '', also: [], where: 'sending' };
    case 'left': return { ...base, main: '', also: [], where: 'left_out' };
    case 'c-not': return { ...base, main: '', also: [], where: 'not_criteria' };
    default: return { ...base, main: '', also: [], where: 'no_response' };
  }
}
const ALL_BITEMS: BItem[] = Array.from(index.values()).map(toBItem).sort((a, b) => natural(a.label, b.label));
const chunk = <T,>(xs: T[], n: number): T[][] => Array.from({ length: Math.ceil(xs.length / n) }, (_, i) => xs.slice(i * n, i * n + n));

const BUYER = page.parts.filter((p) => !p.proposed);
const PROPOSED = page.parts.filter((p) => p.proposed);
const S17 = partByKey('S17')!;
/** The items of the Response Template form that the first placing puts in the overview. */
const MISPLACED = S17.items.filter((i) => i.list === 'requirement').slice(0, 10).map((i) => i.label);
const S9 = partByKey('S9')!, S10 = partByKey('S10')!;
export const M1_TEXT = `${cleanTitle(S9.title)} and ${cleanTitle(S10.title)} look like the same thing (not certain)`;
const OVERVIEW = partByKey('S5')!;
const PARTNERS = partByKey('S7')!;

/** The fixes of the Durham run, told in plain words. `[[S7]]` is a link to a part (`[[S7|words]]` with other words); `{{needs|words}}` is a link to Needs you. */
export interface Fix { id: string; keys: string[]; ask: boolean; found: string; fixing?: string; result: string; notes: Record<string, string> }
const NS = MISPLACED.length;
const sectionsOf = (list: Part[]) => list.filter((p) => p.kind === 'section');
const finalSecs = sectionsOf(page.parts);
const partnersNo = finalSecs.findIndex((p) => p.key === PARTNERS.key) + 1;
const afterPart = finalSecs[partnersNo - 2];
const countIn = (key: string) => Array.from(index.values()).filter((e) => e.place === 'parts' && e.main === key).length;
const OVERVIEW_AFTER = countIn(OVERVIEW.key), TEMPLATE_AFTER = countIn(S17.key);
const OVERVIEW_L = `[[${OVERVIEW.key}|An overview of the solution]]`, TEMPLATE_L = `[[${S17.key}|Proponent Response Template form]]`;
export const FIXES: Record<string, Fix> = {
  O1: {
    id: 'O1', keys: [PARTNERS.key], ask: false,
    found: `[[${PARTNERS.key}]] is a part I added, but it sits between two of the buyer's parts (${buyerBefore()} and ${buyerBefore() + 1}). The buyer's parts should stay in their order.`,
    fixing: `I'm moving [[${PARTNERS.key}]] after the buyer's parts.`,
    result: `[[${PARTNERS.key}]] is now part ${partnersNo}, after [[${afterPart.key}]].`,
    notes: { [PARTNERS.key]: "Moved after the buyer's parts while drafting." },
  },
  K3: {
    id: 'K3', keys: [OVERVIEW.key, S17.key], ask: false,
    found: `I put ${NS} items about the ${TEMPLATE_L} in ${OVERVIEW_L}, but the buyer asks for them in that form.`,
    fixing: `I'm moving ${NS} items from ${OVERVIEW_L} to the ${TEMPLATE_L}, where the buyer asks for them.`,
    result: `I moved them. ${OVERVIEW_L}: ${OVERVIEW_AFTER + NS} → ${OVERVIEW_AFTER} items · [[${S17.key}|Response Template]]: ${TEMPLATE_AFTER - NS} → ${TEMPLATE_AFTER} items.`,
    notes: {
      [S17.key]: `Fixed while drafting: ${NS} items moved here from ${OVERVIEW_L}, because the buyer asks for them in this form.`,
      [OVERVIEW.key]: `Fixed while drafting: ${NS} items moved out to the ${TEMPLATE_L}, because the buyer asks for them in that form.`,
    },
  },
  M1: {
    id: 'M1', keys: [S9.key, S10.key], ask: true,
    found: `These two forms may be the same thing: [[${S9.key}|Workforce Diversity form (Attachment A)]] and [[${S10.key}|Equal Business Opportunity forms (Attachment B)]].`,
    result: 'I left both in, and put a question in Needs you. {{needs|Answer in Needs you}}',
    notes: {},
  },
};
function buyerBefore() {
  const at = BUYER.findIndex((p) => p.key === 'S8');
  return sectionsOf(BUYER.slice(0, at)).length;
}
const beatsOf = (f: Fix): { stage: Stage; say: string }[] => [
  { stage: 'found', say: f.found }, ...(f.fixing ? [{ stage: 'fixing' as Stage, say: f.fixing }] : []), { stage: f.ask ? 'asking' : 'fixed', say: f.result },
];
/** The finding as the build sends it at each beat; the event after the first two keeps the state "open". */
const findEv = (f: Fix, i: number): BuildEvent => {
  const b = beatsOf(f)[i];
  return { kind: 'finding', id: f.id, text: plain(f.found), state: i < beatsOf(f).length - 1 ? 'open' : f.ask ? 'left' : 'fixed', what: plain(f.result), stage: b.stage, say: b.say };
};
/** Every beat stays on screen at least this long at 1x. */
const BEAT = 1750;

const countOf = (list: Item['list']) => Array.from(index.values()).filter((e) => e.item.list === list).length;
const READ: ReadCounts = { requirements: countOf('requirement'), gates: countOf('gate'), criteria: countOf('criterion'), rules: page.parts.reduce((n, p) => n + p.guidance.length, 0) };

export function fullScript(): Timed[] {
  const out: Timed[] = [];
  const at = (t: number, ev: BuildEvent) => out.push({ at: t, ev });
  const line = (t: number, text: string) => at(t, { kind: 'line', text });
  const n = ITEM_TOTAL;
  line(700, 'Step 1 of 5: Reading the requirements');
  line(1500, `Read ${READ.requirements} requirements, ${READ.gates} pass/fail points and ${READ.criteria} criteria`);
  at(1600, { kind: 'read', counts: READ });
  line(2800, 'Step 2 of 5: Finding the parts of the response');
  at(3400, { kind: 'prescribed', titles: BUYER.map((p) => p.title) });
  line(3500, `The buyer sets out ${BUYER.length} parts of its own`);
  at(3900, { kind: 'parts', parts: BUYER.map(refOf) });
  // the proposed parts come in; Partnerships sits between two of the buyer's parts, the rest go at the end
  const misordered: Part[] = [...BUYER.slice(0, BUYER.findIndex((p) => p.key === 'S8')), PARTNERS, ...BUYER.slice(BUYER.findIndex((p) => p.key === 'S8')), ...PROPOSED.filter((p) => p.key !== 'S7')];
  line(5200, `Adding ${PROPOSED.length} parts the buyer did not name: ${PROPOSED.map((p) => cleanTitle(p.title)).join(', ')}`);
  at(5300, { kind: 'parts', parts: misordered.map(refOf) });
  line(6600, 'Step 3 of 5: Placing every item');
  // fix 1: the order of the parts. Found, then fixing, then the part moves and it is fixed.
  at(7000, findEv(FIXES.O1, 0));
  at(7000 + BEAT, findEv(FIXES.O1, 1));
  at(7000 + 2 * BEAT, { kind: 'parts', parts: page.parts.map(refOf) });
  at(7000 + 2 * BEAT, findEv(FIXES.O1, 2));
  const batches = chunk(ALL_BITEMS, 20);
  let tally = 0;
  const b0 = 7000 + 3 * BEAT;
  batches.forEach((b, i) => {
    tally += b.filter((x) => !isCrit(x.label)).length;
    const t = b0 + i * 520;
    at(t, { kind: 'items', items: b.map((x) => (MISPLACED.includes(x.label) ? { ...x, main: OVERVIEW.key } : x)) });
    if (i % 3 === 2) line(t + 10, `Placed ${tally} of ${n} items`);
  });
  const placedAt = b0 + batches.length * 520;
  line(placedAt, `Placed all ${n} items`);
  // fix 2: items placed in the wrong form
  line(placedAt + 400, 'Checking each form against the items placed in it');
  at(placedAt + 500, findEv(FIXES.K3, 0));
  at(placedAt + 500 + BEAT, findEv(FIXES.K3, 1));
  at(placedAt + 500 + 2 * BEAT, { kind: 'items', items: MISPLACED.map((l) => toBItem(index.get(l)!)) });
  at(placedAt + 500 + 2 * BEAT, findEv(FIXES.K3, 2));
  const planAt = placedAt + 500 + 3 * BEAT;
  line(planAt, 'Step 4 of 5: Planning what to write in each part');
  page.parts.forEach((p, i) => at(planAt + 600 + i * 260, { kind: 'written', part: p.key, plan: p.plan }));
  const checkAt = planAt + 600 + page.parts.length * 260 + 400;
  line(checkAt, 'Wrote the must-show points of every part');
  line(checkAt + 300, 'Step 5 of 5: Checking and repairing');
  // fix 3: not sure, so it asks
  at(checkAt + 700, findEv(FIXES.M1, 0));
  at(checkAt + 700 + BEAT, findEv(FIXES.M1, 1));
  line(checkAt + 700 + 2 * BEAT - 1, 'Done checking: I fixed 2 things and have 1 question for you');
  at(checkAt + 700 + 2 * BEAT, { kind: 'done', reply: `Made the outline: ${page.parts.length} parts, ${page.counts.items} items placed. I fixed 2 things on the way and left 1 question for you.` });
  return out;
}

/** The state of a finished outline: every item placed, every part written. The base of a partial replay. */
export function finishedState(): LiveState {
  let ls: LiveState = { ...IDLE, status: 'running', phase: 'place', rows: page.parts.map(refOf), read: READ };
  ls = apply(ls, { kind: 'items', items: ALL_BITEMS });
  for (const p of page.parts) ls = apply(ls, { kind: 'written', part: p.key, plan: p.plan });
  const findings = Object.values(FIXES).map((f): Finding => ({ id: f.id, text: plain(f.found), state: f.ask ? 'left' : 'fixed', what: plain(f.result), beats: beatsOf(f).map((b) => ({ stage: b.stage, text: b.say, seq: 0 })) }));
  return { ...ls, flash: {}, findings };
}

/** A change in words made again for only some parts: their items go back to placing, then their plans are written again. */
export function partialStart(keys: string[]): { live: LiveState; script: Timed[] } {
  const base = finishedState();
  const items = { ...base.items };
  const mine: BItem[] = [];
  for (const [l, it] of Object.entries(items)) if (it.where === 'part' && keys.includes(it.main)) { mine.push(it); delete items[l]; }
  const written = { ...base.written };
  for (const k of keys) delete written[k];
  const live: LiveState = { ...base, items, written, mode: 'partial', touched: keys, status: 'running', phase: 'idle', steps: [], reply: '' };
  const out: Timed[] = [];
  const at = (t: number, ev: BuildEvent) => out.push({ at: t, ev });
  const batches = chunk(mine.sort((a, b) => natural(a.label, b.label)), 20);
  const names = keys.map((k) => cleanTitle(partByKey(k)?.title ?? k));
  at(300, { kind: 'line', text: 'Step 1 of 2: Placing the items again' });
  at(500, { kind: 'line', text: `Making ${names.join(' and ')} again` });
  batches.forEach((b, i) => at(900 + i * 650, { kind: 'items', items: b }));
  const t2 = 900 + batches.length * 650 + 500;
  at(t2, { kind: 'line', text: 'Step 2 of 2: Planning what to write' });
  keys.forEach((k, i) => at(t2 + 800 + i * 1100, { kind: 'written', part: k, plan: partByKey(k)!.plan }));
  const end = t2 + 800 + keys.length * 1100 + 300;
  at(end, { kind: 'done', reply: `Changed the outline: ${names.join(' and ')} made again. The other ${page.parts.length - keys.length} parts stayed as they were.` });
  return { live, script: out };
}
