// The events of a chat message's stream (server-sent events). The stream is not in the OpenAPI schema, so its shape is here.
import type { components } from '../api.gen';

export interface ToolStep {
  name: string;
  label: string;
  ok: boolean;
  /** Logged with stored chats only: the tool's arguments and a short result. */
  args?: Record<string, unknown>;
  summary?: string;
}

export interface PlanStepState { step: string; done: boolean }

/** How a turn was planned: the steps, what the plan assumed, and the facts it would change. `awaiting_approval` is a plan that waits for a yes. */
export interface Planning {
  status?: string;
  steps?: PlanStepState[];
  findings?: string;
  assumed?: string;
  changes?: { op: string; id: string }[];
}

/** What the chat changed in a reply, and what its plan listed but did not change (made by the server, never the model). */
export type Report = components['schemas']['ReportView'];

/** The card a reply ends with: a question and one button for each option (the interface adds "None of these"). */
export type Ask = components['schemas']['AskView'];

/** Which option of a card a click picked: sent with the message so the server need not read it from words. */
export interface Choice { ask_id: string; option: string }

/** Which option of an open question of a response outline a click picked (`option` is the option's key). */
export type OutlineChoice = components['schemas']['OutlineChoiceIn'];

/** The picks of a conflict that clash, handed to the chat to talk through (nothing is recorded). */
export type ConflictChoice = components['schemas']['ConflictChoiceIn'];

/** What a click on a card sends with its message: the card's own choice, an outline question's, or clashing picks of a conflict. Only one. */
export type Pick = { choice: Choice } | { outline_choice: OutlineChoice } | { conflict_choice: ConflictChoice };

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  at: string;
  text: string;
  tools?: ToolStep[];
  conflict_ids?: string[];
  planning?: Planning | null;
  report?: Report | null;
  ask?: Ask | null;
}

export type ChatEvent =
  | { type: 'text'; delta: string }
  | ({ type: 'tool' } & ToolStep)
  | { type: 'progress'; name: string; text: string }
  /** A step of the outline being built (lib/outlineBuild.ts); `event.kind` picks its shape, an unknown kind is ignored. */
  | { type: 'outline_build'; name: string; event: { kind: string } }
  | { type: 'changed'; what?: string[] }
  | { type: 'conflict'; conflict_id: string }
  | ({ type: 'plan' } & Planning)
  | { type: 'error'; message: string }
  | { type: 'done'; message: ChatMessage };
