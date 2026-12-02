// How a chat message that carries a plan is drawn: the plan's steps folded into one line above the answer (or, while it
// waits for a yes, in the tray above the message box), and the message's own words without the plan's text.
import { planMessage, stepItems, type PlanStep } from './chatBlocks';
import type { PlanStepState, Planning, ToolStep } from './chatEvents';

export interface PlanShown {
  steps: PlanStep[];
  /** What the plan assumed, in the assistant's words. */
  assumed: string;
  /** How many facts or conflicts it would change. */
  changes: number;
  /** The assistant showed the plan and waits for a yes. */
  awaiting: boolean;
  /** The customer said yes to this plan before it ran. */
  approved: boolean;
  /** The message without its "Plan:" lines, its "I am assuming" line and its "Shall I go ahead?" question. */
  body: string;
}

const ASSUMING = /(?:^|\n\n)I am assuming:[^\n]*/;
const ASK = /(?:^|\n\n)Shall I go ahead\?[^\n]*/;
const capital = (s: string): string => s.charAt(0).toUpperCase() + s.slice(1);

function stepsOf(given: PlanStepState[], parsed: PlanStep[]): PlanStep[] {
  if (given.length === 0) return parsed;
  return given.map((s) => { const { text, items } = stepItems(s.step); return { text: capital(text), items, done: s.done }; });
}

function metaOf(planning: Planning | null | undefined) {
  const p = planning ?? {};
  return { assumed: p.assumed ?? '', changes: (p.changes ?? []).length, awaiting: p.status === 'awaiting_approval', approved: p.status === 'approved' };
}

/** The plan of a message, from the server's steps when it sent them, else read from the text; null for a message without one. */
export function planOf(text: string, planning?: Planning | null): PlanShown | null {
  const parsed = planMessage(text);
  const steps = stepsOf(planning?.steps ?? [], parsed?.steps ?? []);
  if (steps.length === 0) return null;
  return {
    steps,
    ...metaOf(planning),
    body: (parsed ? parsed.rest : text).replace(ASSUMING, '').replace(ASK, '').trim(),
  };
}

const count = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** The one line a plan is folded into above the answer. */
export function workLabel(plan: PlanShown, tools: ToolStep[], streaming = false): string {
  const n = count(plan.steps.length, 'step', 'steps');
  if (plan.awaiting) return `Proposed a plan of ${n}`;
  const failed = tools.filter((t) => !t.ok).length;
  const tail = failed ? ` · ${count(failed, 'tool', 'tools')} failed` : '';
  if (!streaming) return `Worked through ${n}${plan.approved ? ' you approved' : ''}${tail}`;
  const done = plan.steps.filter((s) => s.done).length;
  return `Working through ${n}${done ? ` · ${done} done` : ''}${tail}`;
}

/** The plans that were approved and then carried out: their answer's line shows the plan, so the proposal is not shown again. */
export function carriedOutPlans(messages: { id: string; role: string; planning?: Planning | null }[]): Set<string> {
  const out = new Set<string>();
  let proposal: string | null = null;
  for (const m of messages) {
    if (m.role !== 'assistant') continue;
    if (proposal && m.planning?.status === 'approved') out.add(proposal);
    proposal = m.planning?.status === 'awaiting_approval' ? m.id : null;
  }
  return out;
}
