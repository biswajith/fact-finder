// The server types some of its answers as free-form objects (`Blob`). These are the shapes the pages read from them, with the
// narrowing done in one place: a field the server stops sending shows up here and nowhere else.
import type { components } from '../api.gen';
import type { ChatMessage } from '../lib/chatEvents';
import type { SummariesView } from './legacyWidgets';

type S = components['schemas'];

/** A picture or table an Overview row's facts come from (DECISIONS 1.16). */
export type Exhibit =
  | { kind: 'picture'; doc_no: number; picture: string; page_label: string }
  | { kind: 'table'; doc_no: number; row: string; rows_cited: number };
/** A change by the bid team a row rests on: a value's key, or a conflict's id, with the words that say what changed. */
export interface RowChange { kind: 'value' | 'conflict'; ref: string; label: string }
export interface SummaryRow { row: string; text: string; page: string; fact_ids: string[]; checked: boolean; time?: string; exhibits?: Exhibit[]; changes?: RowChange[] }
export interface Section {
  key: string; title: string; codes: string[]; rows: SummaryRow[]; source: string; generated_at: string; stale: boolean;
  updating: boolean; fact_count: number; uncovered: string[];
}
export interface Summaries { sections: Section[]; updating: boolean }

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
export interface Report {
  build: { documents: { doc_no: number; doc_id: string; playbook: string; facts: number }[]; facts: number; pages: number } | null;
  documents: ReportDoc[];
  summaries_cost_usd: number;
  model: string;
}

export const asSummaries = (v: SummariesView): Summaries => v as unknown as Summaries;
export const asTimeline = (v: S['TimelineView']): TimelineRow[] => v.rows as unknown as TimelineRow[];
export const asChat = (v: S['ChatMessageView'][]): ChatMessage[] => v as unknown as ChatMessage[];
export const asSessions = (v: Record<string, unknown>[]): SessionRow[] => v as unknown as SessionRow[];
export const asEvents = (v: S['SessionDetail']): LogEvent[] => v.events as unknown as LogEvent[];
export const asReport = (v: S['DevReport']): Report => v as unknown as Report;
