// The chat of the Bids page: its stored messages, clearing it, and sending a message (a stream of events, the bid chat's shapes).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { components } from '../api.gen';
import { getJson, openStream, writeJson } from './http';
import type { ChatEvent, ChatMessage } from '../lib/chatEvents';
import { readEventStream } from '../lib/sse';

/** A message of the Bids-page chat: the bid chat's, with the bids (their IDs) it was asked about. As with the bid chat, the generated view is read as `ChatMessage` (its events carry more than the schema lists). */
export type HomeMessage = ChatMessage & { context: components['schemas']['HomeMessageView']['context'] };
const asHomeChat = (v: components['schemas']['HomeMessageView'][]): HomeMessage[] => v as unknown as HomeMessage[];

export const homeChatKey = ['home-chat'] as const;

export const useHomeMessages = () => useQuery({ queryKey: homeChatKey, queryFn: async () => asHomeChat(await getJson<components['schemas']['HomeMessageView'][]>('/chat')) });

export function useClearHomeChat() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => writeJson<{ ok: boolean }>('DELETE', '/chat'),
    onSuccess: () => qc.invalidateQueries({ queryKey: homeChatKey }),
  });
}

/** Send one message about `context` (bid IDs, none for all) and call `onEvent` for each event of the reply as it arrives. A refusal
 *  (400, 404, 409) throws with the server's own words. Resolves when the stream ends. */
export async function streamHomeChat(message: string, context: string[], onEvent: (e: ChatEvent) => void, signal: AbortSignal): Promise<void> {
  await readEventStream(await openStream('/chat', signal, { message, context }), onEvent);
}
