/** The captured API responses of the Durham bid (scripts/capture_mock_data.py), typed with the generated API types.
 *  A field that is `Blob` in the schema is narrowed here to what the server was seen to send. */
import type { components } from '../src/api.gen';
import billsJson from './data/durham/bids.json';
import bidJson from './data/durham/bid.json';
import factsJson from './data/durham/facts.json';
import detailsJson from './data/durham/fact-details.json';
import conflictsJson from './data/durham/conflicts.json';
import valuesJson from './data/durham/values.json';
import summariesJson from './data/durham/summaries.json';
import timelineJson from './data/durham/timeline.json';
import changesJson from './data/durham/changes.json';
import overviewJson from './data/durham/overview.json';
import overviewBidJson from './data/durham/overview-bid.json';
import overviewAfterJson from './data/durham/overview-after-award.json';
import sessionsJson from './data/durham/chat-sessions.json';
import sessionJson from './data/durham/chat-session.json';
import chatJson from './data/durham/chat.json';
import reportJson from './data/durham/report.json';
import intakeBidJson from './data/durham/intake-bid.json';
import intakePlanJson from './data/durham/intake-plan.json';
import pagePng from './data/durham/page.png';

type S = components['schemas'];
const as = <T,>(x: unknown) => x as T;

export type BidSummary = S['BidSummary'];
export type Fact = S['FactView'];
export type Citation = S['CitationView'];
export type FactItem = S['ItemView'];
export type FactDocument = S['FactDocument'];
export type Conflict = S['ConflictView'];
export type ConflictOption = S['OptionView'];
export type Value = S['ValueView'];
export type Change = S['ChangeView'];
export type BidView = S['BidView'];

export interface SummaryRow { row: string; text: string; page: string; fact_ids: string[]; checked: boolean; time?: string }
export interface Section {
  key: string; title: string; codes: string[]; rows: SummaryRow[]; source: string; generated_at: string; stale: boolean;
  updating: boolean; fact_count: number; uncovered: string[];
}
export interface TimelineRow { fact_id: string; date: string; label: string; time: string; text: string; page: string; replaced: boolean; doc_no: number; internal: boolean }
export interface ChatMessage {
  id: string; role: 'user' | 'assistant'; text: string; at: string;
  tools: { name: string; label: string; ok: boolean; summary?: string }[];
  planning?: { findings?: string; assumed?: string; ask_reason?: string; status?: string; steps?: { step: string; done: boolean }[]; changes?: { op: string; id: string }[] };
}
export interface SessionRow { session_id: string; started: string; run: string; turns: number; current: boolean; totals: { llm_calls: number; llm_seconds: number; tool_calls: number; seconds: number } }
export interface LogEvent { seq: number; event: string; at: string; [k: string]: unknown }
export interface ReportDoc {
  no: number; doc_id: string; calls: number; input_tokens: number; output_tokens: number;
  report: { pages: number; facts: number; votes: number; by_category: Record<string, number>; seconds: { total: number }; facts_votes_agreed: number; facts_votes_split: number };
}
export interface Report { build: { documents: { doc_no: number; doc_id: string; playbook: string; facts: number }[]; facts: number; pages: number }; documents: ReportDoc[]; summaries_cost_usd: number }
export interface Plan {
  total_calls: number; skipped: unknown[]; relate_again: number[];
  estimate: S['EstimateView'];
  documents: { no: number; doc_id: string; file_name: string; playbook: string; units: number; total_calls: number; missing: string[] }[];
}

export const bids = as<BidSummary[]>(billsJson);
export const bid = as<BidView>(bidJson);
export const facts = as<S['FactList']>(factsJson);
export const factDetails = as<Record<string, Fact>>(detailsJson);
export const conflicts = as<Conflict[]>(conflictsJson);
export const values = as<S['ValuesView']>(valuesJson).values;
export const sections = as<{ sections: Section[] }>(summariesJson).sections;
export const timeline = as<{ rows: TimelineRow[] }>(timelineJson).rows;
export const changes = as<Change[]>(changesJson);
export const overviews = {
  All: as<S['OverviewView']>(overviewJson),
  Bid: as<S['OverviewView']>(overviewBidJson),
  'After award': as<S['OverviewView']>(overviewAfterJson),
};
export const chatSessions = as<SessionRow[]>(sessionsJson);
export const chatSession = as<{ session: SessionRow; events: LogEvent[] }>(sessionJson);
export const chat = as<ChatMessage[]>(chatJson);
export const report = as<Report>(reportJson);
export const intakeBid = as<BidView>(intakeBidJson);
export const intakePlan = as<Plan>(intakePlanJson);
export const pageImage = pagePng as unknown as string;

// --- lookups the pages share -------------------------------------------------------------------------------

export const allFacts: Fact[] = facts.items.flatMap((i) => i.facts);
export const factById = new Map(allFacts.map((f) => [f.fact_id, f]));
export const fact = (id: string): Fact | undefined => factDetails[id] ?? factById.get(id);
export const docByNo = new Map(facts.documents.map((d) => [d.no, d]));
export const docName = (no: number) => docByNo.get(no)?.file_name ?? `document ${no}`;
