// How a chat message that carries a plan is drawn: the plan as a card, and the message's own words without the plan's text.
import { planMessage, stepItems, type PlanStep } from './chatBlocks';
import type { PlanStepState, Planning } from './chatEvents';

export interface PlanShown {
  steps: PlanStep[];
  /** What the plan assumed, in the assistant's words. */
  assumed: string;
  /** How many facts or conflicts it would change. */
  changes: number;
  /** The assistant showed the plan and waits for a yes. */
  awaiting: boolean;
  /** The message without its "Plan:" lines and its "I am assuming" line. */
  body: string;
}

const ASSUMING = /(?:^|\n\n)I am assuming:[^\n]*/;
const capital = (s: string): string => s.charAt(0).toUpperCase() + s.slice(1);

function stepsOf(given: PlanStepState[], parsed: PlanStep[]): PlanStep[] {
  if (given.length === 0) return parsed;
  return given.map((s) => { const { text, items } = stepItems(s.step); return { text: capital(text), items, done: s.done }; });
}

function metaOf(planning: Planning | null | undefined) {
  const p = planning ?? {};
  return { assumed: p.assumed ?? '', changes: (p.changes ?? []).length, awaiting: p.status === 'awaiting_approval' };
}

/** The plan of a message, from the server's steps when it sent them, else read from the text; null for a message without one. */
export function planOf(text: string, planning?: Planning | null): PlanShown | null {
  const parsed = planMessage(text);
  const steps = stepsOf(planning?.steps ?? [], parsed?.steps ?? []);
  if (steps.length === 0) return null;
  return {
    steps,
    ...metaOf(planning),
    body: (parsed ? parsed.rest : text).replace(ASSUMING, '').trim(),
  };
}
