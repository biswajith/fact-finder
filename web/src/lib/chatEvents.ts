// The events of a chat message's stream (server-sent events). The stream is not in the OpenAPI schema, so its shape is here.
export interface ToolStep {
  name: string;
  label: string;
  ok: boolean;
  /** Logged with stored chats only: the tool's arguments and a short result. */
  args?: Record<string, unknown>;
  summary?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  at: string;
  text: string;
  tools?: ToolStep[];
  conflict_ids?: string[];
}

export type ChangedWhat = 'facts' | 'conflicts' | 'summaries';

export type ChatEvent =
  | { type: 'text'; delta: string }
  | ({ type: 'tool' } & ToolStep)
  | { type: 'changed'; what: ChangedWhat[] }
  | { type: 'conflict'; conflict_id: string }
  | { type: 'error'; message: string }
  | { type: 'done'; message: ChatMessage };
