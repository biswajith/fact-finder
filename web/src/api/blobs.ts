// The server types some of its answers as free-form objects. These are the shapes the pages read from them, with the narrowing
// done in one place: a field the server stops sending, or sends in another type, shows up here as 0 or '' and nowhere else.
import type { components } from '../api.gen';
import type { CardCost } from './types';

type S = components['schemas'];

/** A calendar the chat made: its events (an estimated one is counted from the time its fact gives after another event), already in date order, and the dates the server left out and why. */
export interface CalendarEvent { name: string; date: string; label: string; time: string; fact_id: string; text: string; page: string; estimated: boolean; after: string; offset: string }
export interface Calendar { id: string; title: string; created: string; events: CalendarEvent[]; dropped: string[] }

type Blob = { [key: string]: unknown };

export const num = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
export const str = (v: unknown): string => (typeof v === 'string' ? v : '');
const blob = (v: unknown): Blob => (v !== null && typeof v === 'object' && !Array.isArray(v) ? { ...v } : {});

/** One event of a chat session's log. Each kind has fields of its own, which the Developer page reads as data. */
export interface LogEvent { seq: number; event: string; at: string; turn_id?: string; [k: string]: unknown }

/** An event of the log, or null for a record that names no event. */
export function eventOf(v: unknown): LogEvent | null {
  const { turn_id, ...b } = blob(v);
  if (typeof b.event !== 'string') return null;
  return { ...b, seq: num(b.seq), event: b.event, at: str(b.at), ...(typeof turn_id === 'string' && turn_id ? { turn_id } : {}) };
}

export const eventsOf = (d: S['SessionDetail']): LogEvent[] => d.events.flatMap((e) => eventOf(e) ?? []);

/** What the build of one document counted (the report's `report` object). */
export interface DocReport { pages: number; facts: number; votes: number; seconds: { total: number }; facts_votes_agreed: number; facts_votes_split: number }

export function reportOf(v: unknown): DocReport {
  const b = blob(v);
  return {
    pages: num(b.pages), facts: num(b.facts), votes: num(b.votes), seconds: { total: num(blob(b.seconds).total) },
    facts_votes_agreed: num(b.facts_votes_agreed), facts_votes_split: num(b.facts_votes_split),
  };
}

export type ReportDoc = Omit<S['DevDocumentRow'], 'report'> & { report: DocReport };

/** What the build counted over the whole bid: each document's playbook and facts, and the totals. */
export interface BuildReport { documents: { doc_no: number; doc_id: string; playbook: string; facts: number }[]; facts: number; pages: number }

export function buildOf(v: unknown): BuildReport | null {
  if (v === null || typeof v !== 'object' || Array.isArray(v)) return null;
  const b = blob(v);
  const docs = Array.isArray(b.documents) ? b.documents.map(blob) : [];
  return {
    documents: docs.map((d) => ({ doc_no: num(d.doc_no), doc_id: str(d.doc_id), playbook: str(d.playbook), facts: num(d.facts) })),
    facts: num(b.facts), pages: num(b.pages),
  };
}

export type Report = Omit<S['DevReport'], 'build' | 'documents' | 'cards'> & { build: BuildReport | null; documents: ReportDoc[]; cards: CardCost[] };

export const readReport = (r: S['DevReport']): Report => ({ ...r, build: buildOf(r.build), documents: r.documents.map((d) => ({ ...d, report: reportOf(d.report) })) });
