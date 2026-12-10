// How a chat message that carries a plan is drawn: the plan's steps folded into one line above the answer (or, while it
// waits for a yes, in the tray above the message box), and the message's own words without the plan's text.
import type { PlanStepState, Planning, ToolStep } from './chatEvents';

/** The steps of a plan the assistant is waiting on, one per line, for the reader to edit. */
export function planLines(p: { plan_text?: string; steps?: { step: string }[] } | null | undefined): string {
  if (p?.steps?.length) return p.steps.map((x, i) => `${i + 1}. ${x.step}`).join('\n');
  const text = (p?.plan_text ?? '').replace(/^\s*Plan:\s*/i, '').trim();
  // "1. look up; 2. report" or "1) look up 2) report" becomes one step a line
  const parts = text.split(/\s*;?\s*(?=\d+[.)]\s)/).map((x) => x.trim().replace(/;$/, '')).filter(Boolean);
  return parts.length > 1 ? parts.join('\n') : text;
}

export interface PlanStep { text: string; items: string[]; done: boolean }

/** A list at the end of a step ("..., including scope, volumes, and terms") as separate items,
 * so a long run of topics can be shown as tags. Fewer than three items stay in the sentence. */
export function stepItems(step: string): { text: string; items: string[] } {
  const m = step.match(/^(.*?)(?:,\s*|\s+)(?:including|such as|covering)\s+(.+?)\.?$/i);
  if (!m) return { text: step, items: [] };
  const items = m[2].split(/\s*,\s*(?:and\s+|or\s+)?|\s+and\s+(?=[^,]*$)/).map((x) => x.trim()).filter(Boolean);
  return items.length >= 3 ? { text: m[1].trim(), items } : { text: step, items: [] };
}

/** An assistant message that shows a plan ("Plan: 1. ...; 2. ..." or "Plan:\n1. ...") split into
 * its steps and the words after it; null for any other message. */
export function planMessage(text: string): { steps: PlanStep[]; rest: string } | null {
  const m = text.match(/^\s*Plan:\s*([\s\S]*?)(?:\n\s*\n([\s\S]*))?$/i);
  if (!m) return null;
  const lines = planLines({ plan_text: m[1].replace(/\n/g, ' ') }).split('\n');
  const steps = lines
    .map((l) => l.replace(/^\s*\d+[.)]\s*/, '').trim())
    .filter(Boolean)
    .map((l) => {
      const done = /^\[done\]\s*/i.test(l);
      const s = l.replace(/^\[done\]\s*/i, '').replace(/;$/, '');
      const { text: t, items } = stepItems(s);
      return { text: t.charAt(0).toUpperCase() + t.slice(1), items, done };
    });
  return steps.length ? { steps, rest: (m[2] ?? '').trim() } : null;
}

export interface PlanShown {
  steps: PlanStep[];
  /** What the plan assumed, in the assistant's words. */
  assumed: string;
  /** The facts, conflicts and matrix rows it would change. */
  changes: { op: string; id: string }[];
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
  return { assumed: p.assumed ?? '', changes: p.changes ?? [], awaiting: p.status === 'awaiting_approval', approved: p.status === 'approved' };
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

const CHANGE_WORD: Record<string, string> = { edit: 'Edit', delete: 'Delete', resolve: 'Resolve conflict', matrix: 'Matrix row' };

/** A change a plan lists in plain words: "Edit", "Delete", "Resolve conflict", "Matrix row". */
export const changeWord = (op: string): string => CHANGE_WORD[op] ?? op;

/** Whether an ID is a fact's (shown as its chip), not a conflict's or a matrix row's. */
export const isFactId = (id: string): boolean => /^[fu]_/.test(id);

const count = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** The one line a plan is folded into above the answer. */
export function workLabel(plan: PlanShown, tools: ToolStep[], streaming = false): string {
  const n = count(plan.steps.length, 'step', 'steps');
  if (plan.awaiting) return `Proposed a plan of ${n}`;
  const failed = tools.filter((t) => !t.ok).length;
  const tail = failed ? ` · ${count(failed, 'tool', 'tools')} failed` : '';
  const done = plan.steps.filter((s) => s.done).length;
  const approved = plan.approved ? ' you approved' : '';
  if (!streaming) return `${done < plan.steps.length ? `Did ${done} of ${n}` : `Worked through ${n}`}${approved}${tail}`;
  return `Working through ${n}${done ? ` · ${done} done` : ''}${tail}`;
}

/** The plans that were approved and then carried out: their answer's line shows the plan, so the proposal is not shown again. */
export function carriedOutPlans(messages: { id?: string; role: string; planning?: Planning | null }[]): Set<string> {
  const out = new Set<string>();
  let proposal: string | null = null;
  for (const m of messages) {
    if (m.role !== 'assistant') continue;
    if (proposal && m.planning?.status === 'approved') out.add(proposal);
    proposal = m.planning?.status === 'awaiting_approval' ? m.id ?? null : null;
  }
  return out;
}

/** What a turn that is still running is doing, for the line under its answer: reading the question, looking things up,
 * working through its plan, or writing the answer (text after the plan has started to arrive). */
export function busyLabel(text: string, planning: Planning | null | undefined, tools: { label: string }[]): string {
  const plan = planOf(text, planning);
  if (plan ? plan.body.trim() : text.trim()) return 'Writing the answer…';
  if (plan) return 'Working through the plan…';
  return tools.length ? 'Looking things up…' : 'Reading your question…';
}
