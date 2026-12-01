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

/** One event of a chat session in a line: what was said, which tool ran with what result, which model call this was. */
export function eventWords(e: LogEvent): string {
  switch (e.event) {
    case 'user_message':
    case 'assistant_message': return clip(String(e.text ?? ''), 160);
    case 'tool': return `${String(e.name)}: ${String(e.summary ?? '')}`;
    case 'llm_call': return `${String(e.purpose)}, round ${String(e.round)}, ${String(e.messages)} messages`;
    case 'plan': return clip(`${Array.isArray(e.steps) ? e.steps.length : 0} steps. ${String(e.findings ?? '')}`, 160);
    default: return '';
  }
}

export const eventName = (e: LogEvent): string => e.event.replace(/_/g, ' ');

/** A session in a row: when it started, and "(current)" for the one the chat is using. */
export const sessionStart = (s: SessionRow): string => `${new Date(s.started).toLocaleString('en-GB')}${s.current ? ' (current)' : ''}`;

/** The session the page opens on: the current one, else the newest (the server lists newest first). */
export const defaultSession = (sessions: SessionRow[]): string => (sessions.find((s) => s.current) ?? sessions[0])?.session_id ?? '';
