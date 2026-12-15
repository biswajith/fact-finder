// The events of a chat message's stream (server-sent events). The stream is not in the OpenAPI schema, so its shape is here.
import type { components } from '../api.gen';

export type ToolStep = components['schemas']['ToolStepView'];

export type PlanStepState = components['schemas']['PlanStepView'];

/** How a turn was planned: the steps, what the plan assumed, and the facts it would change. `awaiting_approval` is a plan that waits for a yes. */
export type Planning = components['schemas']['PlanningView'];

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

/** What a click on a card sends with its message: the card's own choice, an outline question's, clashing picks of a conflict, or a conflict to talk through. Only one. */
/** A conflict handed to the chat to decide: `suggestion` is the index of the suggestion clicked, null for the user's own words. */
export interface ConflictTalk { conflict_id: string; suggestion: number | null }

export type Pick = { choice: Choice } | { outline_choice: OutlineChoice } | { conflict_choice: ConflictChoice } | { conflict_talk: ConflictTalk };

export type ChatMessage = components['schemas']['ChatMessageView'];

export type ChatEvent =
  | { type: 'text'; delta: string }
  | ({ type: 'tool'; bid?: string } & ToolStep)
  | { type: 'progress'; name: string; text: string }
  /** A step of the outline being built (lib/outlineBuild.ts); `event.kind` picks its shape, an unknown kind is ignored. */
  | { type: 'outline_build'; name: string; event: { kind: string } }
  | { type: 'changed'; what?: string[] }
  | { type: 'conflict'; conflict_id: string }
  | ({ type: 'plan' } & Planning)
  | { type: 'error'; message: string }
  | { type: 'done'; message: ChatMessage };
