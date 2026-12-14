// The Developer page's numbers and words: the run report, the costs and the events of a chat session.
import type { LogEvent, ReportDoc } from '../api/blobs';
import type { ChatTiming, SessionRow, TimingGroup } from '../api/types';
import { chartColours } from './chartView';

export const num = (x: number): string => x.toLocaleString('en-GB');

/** Seconds as "3.2 s", or minutes from a minute and a half on. */
export const secondsWords = (x: number): string => (x < 90 ? `${x.toFixed(1)} s` : `${(x / 60).toFixed(1)} min`);

export const tokenTotals = (docs: ReportDoc[]): { input: number; output: number; calls: number } =>
  docs.reduce((t, d) => ({ input: t.input + d.input_tokens, output: t.output + d.output_tokens, calls: t.calls + d.calls }), { input: 0, output: 0, calls: 0 });

/** Dollars as "$0.0123": reading a document costs cents, so four places; "unpriced" when the model has no known price. */
export const dollars = (x: number | null | undefined): string => (x == null ? 'unpriced' : `$${x.toFixed(4)}`);

/** What reading all the documents cost; null when any of them could not be priced. */
export const readingCost = (docs: ReportDoc[]): number | null =>
  docs.reduce<number | null>((t, d) => (t === null || d.cost_usd == null ? null : t + d.cost_usd), 0);

const clip = (s: string, n: number): string => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

const toolNames = (e: LogEvent): string[] =>
  Array.isArray(e.tool_calls) ? [...new Set(e.tool_calls.map((c) => String((c as { name?: unknown }).name ?? '')).filter(Boolean))] : [];

/** What became of a model call no model answered: "failed", or "replaced" (a draft that a later call replaced). The server decides
 * (`call_state`, from chat/faults.py: one rule for the page and the empty-reply flag); '' for a call a model answered. */
export function callState(e: LogEvent): '' | 'failed' | 'replaced' {
  if (e.event !== 'llm_call' || e.model) return '';
  return e.call_state === 'replaced' ? 'replaced' : 'failed';
}

/** A model call in a line: its plain name (`label`, the server's: chat/timing.py), the tools it asked for, how many messages it
 * was sent; marked failed when it errored or nothing explains it, or "draft, replaced by a later call". Until the server's name is
 * here, the call's purpose stands in. */
function callLine(e: LogEvent, label: string | undefined): string {
  const tools = toolNames(e);
  const state = callState(e);
  const asked = state === 'failed' ? 'failed (no answer)' : state === 'replaced' ? 'draft, replaced by a later call' : tools.length ? `asked for ${tools.join(', ')}` : 'no tool asked';
  return `${label ?? String(e.purpose)}: ${asked} · ${String(e.messages)} messages sent`;
}

/** What each kind of event says in a line; a kind not listed says nothing. */
const EVENT_WORDS: Record<string, (e: LogEvent, label?: string) => string> = {
  user_message: (e) => clip(String(e.text ?? ''), 160),
  assistant_message: (e) => clip(String(e.text ?? ''), 160),
  tool: (e) => `${String(e.name)}: ${String(e.summary ?? '')}`,
  llm_call: callLine,
  fault: (e) => `${faultName(String(e.kind))}: ${String(e.detail ?? '')}`,
  plan: (e) => clip(`${Array.isArray(e.steps) ? e.steps.length : 0} steps. ${String(e.findings ?? '')}`, 160),
};

/** One event of a chat session in a line: what was said, which tool ran with what result, which model call this was. */
export const eventWords = (e: LogEvent, label?: string): string => (Object.hasOwn(EVENT_WORDS, e.event) ? EVENT_WORDS[e.event](e, label) : '');

/** The faults the chat flags in its own turns (chat/faults.py), in words. A flag is a pointer to look at, not a verdict. */
const FAULT_NAMES: Record<string, string> = {
  unbacked_refusal: 'refusal no tool gave', raw_code: 'raw code in the reply', user_repeats: 'user repeats', change_not_made: 'change not made', empty_reply: 'empty reply',
};

export const faultName = (kind: string): string => FAULT_NAMES[kind] ?? kind.replace(/_/g, ' ');

const NAMES: Record<string, string> = { llm_call: 'model call', user_message: 'question', assistant_message: 'answer' };

export const eventName = (e: LogEvent): string => NAMES[e.event] ?? e.event.replace(/_/g, ' ');

/** A session in a row: when it started, and "(current)" for the one the chat is using. */
export const sessionStart = (s: SessionRow): string => `${new Date(s.started).toLocaleString('en-GB')}${s.current ? ' (current)' : ''}`;

/** The session the page opens on: the current one, else the newest (the server lists newest first). */
export const defaultSession = (sessions: SessionRow[]): string => (sessions.find((s) => s.current) ?? sessions[0])?.session_id ?? '';

/** One question of a chat session and what answering it took. Time is from the question to the last event of the turn. */
export interface TurnRow {
  turn_id: string; question: string; llm_calls: number; failed_llm: number; tool_calls: number; failed_tools: number; seconds: number;
  input_tokens: number; cached_tokens: number; output_tokens: number; cost_usd: number | null; finished: boolean;
  faults: string[]; // the kind of each fault event of the turn, in the order logged
}

const n = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0);

function addCall(t: TurnRow, e: LogEvent): void {
  t.llm_calls += 1;
  if (!e.model) { // no model answered: no tokens and nothing to pay. A real failure is why a turn does not finish; a replaced draft is not one
    if (callState(e) === 'failed') t.failed_llm += 1;
    return;
  }
  t.input_tokens += n(e.input_tokens);
  t.cached_tokens += n(e.cached_tokens);
  t.output_tokens += n(e.output_tokens);
  t.cost_usd = t.cost_usd === null || typeof e.cost_usd !== 'number' ? null : t.cost_usd + e.cost_usd; // one unpriced call: unpriced
}

function addEvent(t: TurnRow, e: LogEvent): void {
  if (e.event === 'user_message' && !t.question) t.question = String(e.text ?? '');
  if (e.event === 'turn_end') t.finished = true;
  if (e.event === 'fault') t.faults.push(String(e.kind));
  if (e.event === 'tool') {
    t.tool_calls += 1;
    if (e.ok === false) t.failed_tools += 1;
  }
  if (e.event === 'llm_call') addCall(t, e);
}

const blankTurn = (turn_id: string): TurnRow => ({
  turn_id, question: '', llm_calls: 0, failed_llm: 0, tool_calls: 0, failed_tools: 0, seconds: 0,
  input_tokens: 0, cached_tokens: 0, output_tokens: 0, cost_usd: 0, finished: false, faults: [],
});

/** The turns of a session in the order they were asked, from its events; events with no turn are left out. A turn
 * without a turn_end did not finish (it failed, was stopped, or is still running). */
export function turnsOf(events: LogEvent[]): TurnRow[] {
  const turns = new Map<string, TurnRow>();
  const span = new Map<string, [number, number]>();
  for (const e of events) {
    if (!e.turn_id) continue;
    const t = turns.get(e.turn_id) ?? blankTurn(e.turn_id);
    turns.set(e.turn_id, t);
    addEvent(t, e);
    const at = Date.parse(e.at);
    if (Number.isNaN(at)) continue;
    const [a, b] = span.get(e.turn_id) ?? [at, at];
    span.set(e.turn_id, [Math.min(a, at), Math.max(b, at)]);
  }
  return [...turns.values()].map((t) => {
    const [a, b] = span.get(t.turn_id) ?? [0, 0];
    return { ...t, seconds: (b - a) / 1000 };
  });
}

/** What a whole session took, from its turns. */
interface SessionTotals {
  turns: number; answered: number; seconds: number; cost_usd: number | null;
  input_tokens: number; cached_tokens: number; output_tokens: number; failed: number; faults: number;
}

export function sessionTotals(turns: TurnRow[]): SessionTotals {
  const t: SessionTotals = { turns: turns.length, answered: 0, seconds: 0, cost_usd: 0, input_tokens: 0, cached_tokens: 0, output_tokens: 0, failed: 0, faults: 0 };
  for (const r of turns) {
    t.answered += r.finished ? 1 : 0;
    t.seconds += r.seconds;
    t.cost_usd = t.cost_usd === null || r.cost_usd === null ? null : t.cost_usd + r.cost_usd;
    t.input_tokens += r.input_tokens;
    t.cached_tokens += r.cached_tokens;
    t.output_tokens += r.output_tokens;
    t.failed += r.failed_llm + r.failed_tools;
    t.faults += r.faults.length;
  }
  return t;
}

/** The share of input tokens that were cached, as "65%"; "0%" with no input. */
export const cachedShare = (cached: number, input: number): string => `${input ? Math.round((cached / input) * 100) : 0}%`;

/** A token count in a few characters: "748", "13k", "139k", "1.2M". */
export function tokensShort(x: number): string {
  if (x < 1000) return String(x);
  if (x < 1_000_000) return `${Math.round(x / 1000)}k`;
  return `${(x / 1_000_000).toFixed(1)}M`;
}

/** What one step of a turn took, in a line: a model call's time, tokens and cost; a tool's time. "" when nothing is known. */
export function stepCost(e: LogEvent): string {
  const secs = typeof e.seconds === 'number' ? secondsWords(e.seconds) : '';
  if (e.event === 'tool') return secs;
  if (e.event !== 'llm_call') return '';
  if (!e.model) return [secs, callState(e) === 'replaced' ? 'replaced' : 'no answer'].filter(Boolean).join(' · ');
  const input = n(e.input_tokens);
  return [secs, `${tokensShort(input)} in (${cachedShare(n(e.cached_tokens), input)} cached)`, `${tokensShort(n(e.output_tokens))} out`,
    dollars(typeof e.cost_usd === 'number' ? e.cost_usd : null)].filter(Boolean).join(' · ');
}

/** A step that went wrong: a tool that failed, a model call no model answered, or a fault the chat flagged. */
export const stepFailed = (e: LogEvent): boolean => (e.event === 'tool' && e.ok === false) || callState(e) === 'failed' || e.event === 'fault';

/** What went wrong in a turn, in words: "1 model call failed, 1 tool failed"; "" when nothing did. */
export function failureWords(t: Pick<TurnRow, 'failed_llm' | 'failed_tools'>): string {
  const parts = [];
  if (t.failed_llm) parts.push(`${t.failed_llm} model call${t.failed_llm > 1 ? 's' : ''} failed`);
  if (t.failed_tools) parts.push(`${t.failed_tools} tool${t.failed_tools > 1 ? 's' : ''} failed`);
  return parts.join(', ');
}

/** The kinds of fault a turn has, each once, in the order first logged. */
export const faultKinds = (t: Pick<TurnRow, 'faults'>): string[] => [...new Set(t.faults)];

/** The faults of every session of a bid by kind, most first: from the sessions list (the server counts them). */
export function faultCounts(sessions: SessionRow[]): [string, number][] {
  const sum = new Map<string, number>();
  for (const s of sessions) for (const [kind, n] of Object.entries(s.faults)) sum.set(kind, (sum.get(kind) ?? 0) + n);
  return [...sum].sort((a, b) => b[1] - a[1]);
}

// --- where the time went (chat/timing.py groups the log; the words and the order are the server's) ---

/** The colour of each stage in the bars: the first six are the chat charts' own colours, the rest are more Spectrum colours.
 * The same stage is always the same colour. */
const STAGE_COLOURS: Record<string, string> = {
  breakdown: chartColours[0], 'explore: lookups': chartColours[1], 'explore: propose': chartColours[2], 'loop: tools': chartColours[3],
  'loop: tick only': chartColours[4], 'loop: draft': chartColours[5],
  compose: 'var(--spectrum-global-color-indigo-600)', judge: 'var(--spectrum-global-color-yellow-600)',
  'writeup plan': 'var(--spectrum-global-color-celery-600)', 'writeup write': 'var(--spectrum-global-color-chartreuse-600)',
  tools: 'var(--spectrum-global-color-fuchsia-600)', 'not in a call or tool': 'var(--spectrum-global-color-gray-500)',
};

export const stageColour = (group: string): string => STAGE_COLOURS[group] ?? 'var(--spectrum-global-color-gray-600)';

/** A stage shorter than this share of the bar is named in the legend only. */
const TINY = 0.06;

export const percent = (share: number | null): string => (share === null ? '-' : `${Math.round(share * 100)}%`);

/** One stage of a turn in the bar: its width is its share of the stages' seconds, so the bar always fills. */
export interface Piece { group: string; label: string; seconds: number; width: number; colour: string; tiny: boolean }

/** The stages that took time, in the server's order, with the width each gets. Calls made inside a tool (`parallel`) are not stages of
 * the turn's own time: they ran at the same time and are inside the tool's seconds, so they get no piece (`parallelWords` names them). */
export function barPieces(groups: TimingGroup[]): Piece[] {
  const used = groups.filter((g) => g.seconds > 0 && !g.parallel);
  const whole = used.reduce((t, g) => t + g.seconds, 0);
  return used.map((g) => ({ group: g.group, label: g.label, seconds: g.seconds, width: g.seconds / whole, colour: stageColour(g.group), tiny: g.seconds / whole < TINY }));
}

/** What the bar says to a screen reader: every stage with its seconds, the small ones too. */
export const barLabel = (pieces: Piece[]): string => `Time by stage: ${pieces.map((p) => `${p.label} ${secondsWords(p.seconds)}`).join(', ')}`;

/** The stages that took time, longest first; the calls made inside tools (added up, so they look long) come after them. */
export const biggestFirst = (groups: TimingGroup[]): TimingGroup[] => {
  const used = groups.filter((g) => g.seconds > 0).sort((a, b) => b.seconds - a.seconds);
  return [...used.filter((g) => !g.parallel), ...used.filter((g) => g.parallel)];
};

/** "Calls in parallel inside tools, seconds added up: Placing parts 99 s, ..."; "" when no call ran inside a tool. */
export function parallelWords(groups: TimingGroup[]): string {
  const inside = groups.filter((g) => g.seconds > 0 && g.parallel);
  return inside.length ? `Calls in parallel inside tools, seconds added up: ${inside.map((g) => `${g.label} ${secondsWords(g.seconds)}`).join(', ')}.` : '';
}

/** "Most of the time: Splitting the question, 5.2 s (37%). The first words showed at 11.9 s."; "" when nothing took time. */
export function mostWords(groups: TimingGroup[], firstWordsAt: number | null): string {
  const top = biggestFirst(groups)[0];
  if (!top || top.parallel) return '';
  const first = firstWordsAt === null ? '' : ` The first words showed at ${secondsWords(firstWordsAt)}.`;
  return `Most of the time: ${top.label}, ${secondsWords(top.seconds)} (${percent(top.share)}).${first}`;
}

/** The "Worth knowing" lines: the counts the timing keeps, each only when it is not zero. */
export function worthKnowing(t: Pick<ChatTiming, 'turns' | 'from_lookups' | 'drafts' | 'tick_only' | 'refused'>): string[] {
  const refused = t.refused.reduce((n, r) => n + r.count, 0);
  const lines = [
    t.from_lookups ? `${t.from_lookups} of ${t.turns} questions were answered from the lookups alone.` : '',
    t.drafts ? `${t.drafts} draft answer${t.drafts > 1 ? 's were' : ' was'} written and then replaced.` : '',
    t.tick_only ? `${t.tick_only} round${t.tick_only > 1 ? 's' : ''} only ticked steps off.` : '',
    refused ? `${refused} plan call${refused > 1 ? 's were' : ' was'} refused: ${t.refused.map((r) => `${r.reason} (${r.count})`).join('; ')}.` : '',
  ];
  return lines.filter(Boolean);
}
