// A chat reply as it arrives: the events of one turn folded into what the panel draws while the answer is still coming.
import type { ChatEvent, ChatMessage, Planning, ToolStep } from './chatEvents';
import { applyBuild, emptyDraft, knownBuildEvent, type OutlineDraft } from './outlineBuild';

/** A line a running tool said about its work. */
export interface ProgressLine { name: string; text: string; done: boolean }

export interface Pending {
  /** What the customer sent, shown until the stored history has it. */
  user: string;
  text: string;
  tools: ToolStep[];
  conflictIds: string[];
  planning: Planning | null;
  /** Every line a long tool (like the outline) said about its work this turn, in order. A line is done once a later line arrives or
   *  its tool's own event does; the one line not done is what a running tool is doing now. */
  progress: ProgressLine[];
  /** The outline as the outline tool builds it this turn; null until its first build event (a run that sends none keeps it null). */
  build: OutlineDraft | null;
  /** The error the server reported, "" for none. */
  error: string;
}

export const startPending = (user: string): Pending => ({ user, text: '', tools: [], conflictIds: [], planning: null, progress: [], build: null, error: '' });

/** A tool that ended: its step is added, and the lines it said are done. */
const withTool = (p: Pending, e: ToolStep): Pending =>
  ({ ...p, progress: p.progress.map((l) => (l.name === e.name ? { ...l, done: true } : l)), tools: [...p.tools, { name: e.name, label: e.label, ok: e.ok }] });

/** A new line: every line before it is done. */
const withLine = (p: Pending, name: string, text: string): Pending =>
  ({ ...p, progress: [...p.progress.map((l) => (l.done ? l : { ...l, done: true })), { name, text, done: false }] });

/** A step of the outline being built: the draft starts with the first event of a kind the web knows. */
const withBuild = (p: Pending, e: { kind: string }): Pending => (knownBuildEvent(e) ? { ...p, build: applyBuild(p.build ?? emptyDraft(), e) } : p);

/** A failed turn is stored with the error as its text, so the stored message says it and the error card does not repeat it. */
const withDone = (p: Pending, m: ChatMessage): Pending => (p.error && m.text === p.error ? { ...p, error: '' } : p);

/** What a running tool is doing now: its latest line, or null when no tool is saying anything. */
export const currentLine = (p: Pending): ProgressLine | null => {
  const last = p.progress[p.progress.length - 1];
  return last && !last.done ? last : null;
};

export function applyEvent(p: Pending, e: ChatEvent): Pending {
  switch (e.type) {
    case 'text': return { ...p, text: p.text + e.delta };
    case 'progress': return withLine(p, e.name, e.text);
    case 'tool': return withTool(p, e);
    case 'outline_build': return withBuild(p, e.event);
    case 'conflict': return { ...p, conflictIds: [...p.conflictIds, e.conflict_id] };
    case 'plan': return { ...p, planning: { status: e.status, steps: e.steps, findings: e.findings, assumed: e.assumed, changes: e.changes } };
    case 'error': return { ...p, error: e.message };
    case 'done': return withDone(p, e.message);
    default: return p;
  }
}

/** Whether an event means something changed on the server that the pages may show. */
export const changesData = (e: ChatEvent): boolean => e.type === 'changed' || e.type === 'conflict';

/** The history with the turn that just ended added, so the panel never shows the answer twice (once as the stored message, once as the
 *  one on its way). The stored copy replaces it when the history is fetched again. A stream that ended without a final message keeps
 *  what arrived. */
export function appendTurn(history: ChatMessage[], p: Pending, final: ChatMessage | null, now: string): ChatMessage[] {
  const user: ChatMessage = { id: `local_u_${now}`, role: 'user', at: now, text: p.user };
  const kept: ChatMessage | null = final ?? (p.text || p.tools.length
    ? { id: `local_a_${now}`, role: 'assistant', at: now, text: p.text, tools: p.tools, conflict_ids: p.conflictIds, planning: p.planning }
    : null);
  return kept ? [...history, user, kept] : history;
}
