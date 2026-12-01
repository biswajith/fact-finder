// The Developer page's numbers and words: the run report, the costs and the events of a chat session.
import type { LogEvent, ReportDoc, SessionRow } from '../api/blobs';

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

/** What the chat was doing when it called the model, by the `purpose` the log records (chat/explore.py, chat/rounds.py). */
const STAGES: Record<string, string> = {
  plan_explore: 'Looking things up before the plan',
  plan_heavy: 'Writing the plan',
  loop: 'Carrying out the plan',
  final: 'Last round of the plan',
  compose: 'Writing the answer',
};

const toolNames = (e: LogEvent): string[] =>
  Array.isArray(e.tool_calls) ? [...new Set(e.tool_calls.map((c) => String((c as { name?: unknown }).name ?? '')).filter(Boolean))] : [];

/** A model call in a line: its stage and round, the tools it asked for, how many messages it was sent; marked failed when
 * no model answered (no `model`). */
function callLine(e: LogEvent): string {
  const stage = STAGES[String(e.purpose)] ?? String(e.purpose);
  const round = e.round == null ? '' : `, round ${String(e.round)}`;
  const tools = toolNames(e);
  const asked = !e.model ? 'failed (no answer)' : tools.length ? `asked for ${tools.join(', ')}` : 'no tool asked';
  return `${stage}${round}: ${asked} · ${String(e.messages)} messages sent`;
}

/** One event of a chat session in a line: what was said, which tool ran with what result, which model call this was. */
export function eventWords(e: LogEvent): string {
  switch (e.event) {
    case 'user_message':
    case 'assistant_message': return clip(String(e.text ?? ''), 160);
    case 'tool': return `${String(e.name)}: ${String(e.summary ?? '')}`;
    case 'llm_call': return callLine(e);
    case 'plan': return clip(`${Array.isArray(e.steps) ? e.steps.length : 0} steps. ${String(e.findings ?? '')}`, 160);
    default: return '';
  }
}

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
}

const n = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0);

function addCall(t: TurnRow, e: LogEvent): void {
  t.llm_calls += 1;
  if (!e.model) { // the call failed: no model answered, so no tokens and nothing to pay (it is why a turn does not finish)
    t.failed_llm += 1;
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
  if (e.event === 'tool') {
    t.tool_calls += 1;
    if (e.ok === false) t.failed_tools += 1;
  }
  if (e.event === 'llm_call') addCall(t, e);
}

const blankTurn = (turn_id: string): TurnRow => ({
  turn_id, question: '', llm_calls: 0, failed_llm: 0, tool_calls: 0, failed_tools: 0, seconds: 0,
  input_tokens: 0, cached_tokens: 0, output_tokens: 0, cost_usd: 0, finished: false,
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

/** Calls as "5", or "5 (1 failed)". */
export const callWords = (calls: number, failed: number): string => (failed ? `${calls} (${failed} failed)` : String(calls));

/** What a whole session took, from its turns. */
export interface SessionTotals {
  turns: number; answered: number; seconds: number; cost_usd: number | null;
  input_tokens: number; cached_tokens: number; output_tokens: number; failed: number;
}

export function sessionTotals(turns: TurnRow[]): SessionTotals {
  const t: SessionTotals = { turns: turns.length, answered: 0, seconds: 0, cost_usd: 0, input_tokens: 0, cached_tokens: 0, output_tokens: 0, failed: 0 };
  for (const r of turns) {
    t.answered += r.finished ? 1 : 0;
    t.seconds += r.seconds;
    t.cost_usd = t.cost_usd === null || r.cost_usd === null ? null : t.cost_usd + r.cost_usd;
    t.input_tokens += r.input_tokens;
    t.cached_tokens += r.cached_tokens;
    t.output_tokens += r.output_tokens;
    t.failed += r.failed_llm + r.failed_tools;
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
  if (!e.model) return [secs, 'no answer'].filter(Boolean).join(' · ');
  const input = n(e.input_tokens);
  return [secs, `${tokensShort(input)} in (${cachedShare(n(e.cached_tokens), input)} cached)`, `${tokensShort(n(e.output_tokens))} out`,
    dollars(typeof e.cost_usd === 'number' ? e.cost_usd : null)].filter(Boolean).join(' · ');
}

/** A step that went wrong: a tool that failed or a model call no model answered. */
export const stepFailed = (e: LogEvent): boolean => (e.event === 'tool' && e.ok === false) || (e.event === 'llm_call' && !e.model);

/** What went wrong in a turn, in words: "1 model call failed, 1 tool failed"; "" when nothing did. */
export function failureWords(t: Pick<TurnRow, 'failed_llm' | 'failed_tools'>): string {
  const parts = [];
  if (t.failed_llm) parts.push(`${t.failed_llm} model call${t.failed_llm > 1 ? 's' : ''} failed`);
  if (t.failed_tools) parts.push(`${t.failed_tools} tool${t.failed_tools > 1 ? 's' : ''} failed`);
  return parts.join(', ');
}
