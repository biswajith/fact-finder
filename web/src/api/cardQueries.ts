// The Overview's cards: the list (asked again while one is waiting or being written), writing one or all, and the stream of the
// cards being written. The server writes in the background; nothing here waits for it.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, getJson, messageOf, writeJson } from './http';
import { keys } from './queries';
import type { CardsQueued, CardsView } from './types';
import { readEventStream } from '../lib/sse';
import type { CardEvent } from '../lib/cardsView';

const POLL_MS = 2500;

/** The bid's cards, asked again every few seconds while any is queued or running. */
export const useCards = (bid: string) =>
  useQuery({
    queryKey: keys.cards(bid),
    queryFn: () => getJson<CardsView>(`/bids/${bid}/cards`),
    refetchInterval: (q) => (q.state.data?.busy ? POLL_MS : false),
  });

/** Write one card again (it is queued; the list and the stream show it being written). */
export function useWriteCard(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cardId: string) => writeJson<CardsQueued>('POST', `/bids/${bid}/cards/${encodeURIComponent(cardId)}/write`),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.cards(bid) }),
  });
}

/** Write every card with no answer, a failed one or a stale one; a fresh answer is left alone. */
export function useWriteAll(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => writeJson<CardsQueued>('POST', `/bids/${bid}/cards/write`),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.cards(bid) }),
  });
}

/** Open the stream of the cards being written and call `onEvent` for each event. Resolves when the server ends it (no card is waiting or running). */
export async function streamCards(bid: string, onEvent: (e: CardEvent) => void, signal: AbortSignal): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`/api/bids/${bid}/overview/stream`, { signal, headers: { Accept: 'text/event-stream' } });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError('Cannot reach the server. Is it running?', 0);
  }
  if (!res.ok) throw new ApiError(await messageOf(res), res.status);
  if (!res.body) throw new ApiError('The server sent no stream.', 0);
  await readEventStream<CardEvent>(res.body, onEvent);
}
