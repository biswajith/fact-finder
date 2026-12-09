// The server types some of its answers as free-form objects (`Blob`). These are the shapes the pages read from them, with the
// narrowing done in one place: a field the server stops sending shows up here and nowhere else.
import type { components } from '../api.gen';
import type { ChatMessage } from '../lib/chatEvents';

type S = components['schemas'];

export interface TimelineRow { fact_id: string; date: string; label: string; time: string; text: string; stated_label: string; page: string; replaced: boolean; doc_no: number; internal: boolean }

/** A calendar the chat made: its events (an estimated one is counted from the time its fact gives after another event), already in date order, and the dates the server left out and why. */
export interface CalendarEvent { name: string; date: string; label: string; time: string; fact_id: string; text: string; page: string; estimated: boolean; after: string; offset: string }
export interface Calendar { id: string; title: string; created: string; events: CalendarEvent[]; dropped: string[] }

export interface Totals { llm_calls: number; llm_seconds: number; tool_calls: number; seconds: number }
export interface SessionRow { session_id: string; started: string; run: string; turns: number; current: boolean; totals: Totals }
export interface LogEvent { seq: number; event: string; at: string; turn_id?: string; [k: string]: unknown }

export interface ReportDoc {
  no: number; doc_id: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number | null;
  report: { pages: number; facts: number; votes: number; seconds: { total: number }; facts_votes_agreed: number; facts_votes_split: number };
}
/** One write of an Overview card: when, why, what it cost and what failed (a row of the report's `cards`: each card's last run). */
export interface CardCost { card: string; written_at: string; reason: string; cost_usd: number; error: string }
export interface Report {
  build: { documents: { doc_no: number; doc_id: string; playbook: string; facts: number }[]; facts: number; pages: number } | null;
  documents: ReportDoc[];
  cards: CardCost[];
  cards_cost_usd: number;
  model: string;
  problems: string[];
}

export const asTimeline = (v: S['TimelineView']): TimelineRow[] => v.rows as unknown as TimelineRow[];
export const asChat = (v: S['ChatMessageView'][]): ChatMessage[] => v as unknown as ChatMessage[];
export const asSessions = (v: Record<string, unknown>[]): SessionRow[] => v as unknown as SessionRow[];
export const asEvents = (v: S['SessionDetail']): LogEvent[] => v.events as unknown as LogEvent[];
export const asReport = (v: S['DevReport']): Report => v as unknown as Report;
