// A chat reply as it arrives: the events of one turn folded into what the panel draws while the answer is still coming.
import type { ChatEvent, ChatMessage, Planning, ToolStep } from './chatEvents';

export interface Pending {
  /** What the customer sent, shown until the stored history has it. */
  user: string;
  text: string;
  tools: ToolStep[];
  conflictIds: string[];
  planning: Planning | null;
  /** The latest line a running tool said about its work (a long tool, like the outline), gone when that tool's own event arrives. */
  progress: { name: string; text: string } | null;
  /** The error the server reported, "" for none. */
  error: string;
}

export const startPending = (user: string): Pending => ({ user, text: '', tools: [], conflictIds: [], planning: null, progress: null, error: '' });

/** A tool that ended: its step is added, and the progress line it was saying goes. */
const withTool = (p: Pending, e: ToolStep): Pending =>
  ({ ...p, progress: p.progress?.name === e.name ? null : p.progress, tools: [...p.tools, { name: e.name, label: e.label, ok: e.ok }] });

export function applyEvent(p: Pending, e: ChatEvent): Pending {
  switch (e.type) {
    case 'text': return { ...p, text: p.text + e.delta };
    case 'progress': return { ...p, progress: { name: e.name, text: e.text } };
    case 'tool': return withTool(p, e);
    case 'conflict': return { ...p, conflictIds: [...p.conflictIds, e.conflict_id] };
    case 'plan': return { ...p, planning: { status: e.status, steps: e.steps, findings: e.findings, assumed: e.assumed, changes: e.changes } };
    case 'error': return { ...p, error: e.message };
    // A failed turn is stored with the error as its text, so the stored message says it and the error card does not repeat it.
    case 'done': return p.error && e.message.text === p.error ? { ...p, error: '' } : p;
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
