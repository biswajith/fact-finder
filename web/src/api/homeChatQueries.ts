// The chat of the Bids page: its stored messages, clearing it, and sending a message (a stream of events, the bid chat's shapes).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { HomeMessage } from './types';
import { getJson, openStream, writeJson } from './http';
import type { ChatEvent } from '../lib/chatEvents';
import { readEventStream } from '../lib/sse';

export const homeChatKey = ['home-chat'] as const;

export const useHomeMessages = () => useQuery({ queryKey: homeChatKey, queryFn: () => getJson<HomeMessage[]>('/chat') });

export function useClearHomeChat() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => writeJson<{ ok: boolean }>('DELETE', '/chat'),
    onSuccess: () => qc.invalidateQueries({ queryKey: homeChatKey }),
  });
}

/** Send one message about `context` (bid IDs, none for all), with the role picked under "Acting as" ("" for none), and call `onEvent` for each event of the reply as it arrives. A refusal
 *  (400, 404, 409) throws with the server's own words. Resolves when the stream ends. */
export async function streamHomeChat(message: string, context: string[], actingAs: string, onEvent: (e: ChatEvent) => void, signal: AbortSignal): Promise<void> {
  await readEventStream(await openStream('/chat', signal, { message, context, acting_as: actingAs }), onEvent);
}
