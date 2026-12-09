// The Overview's cards: the list (asked again while one is waiting or being written), writing one or all, adding, editing, resetting and
// deleting one, and the stream of the cards being written. The server writes in the background; nothing here waits for it.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, getJson, messageOf, writeJson } from './http';
import { keys } from './queries';
import { changed } from './changed';
import type { Card, CardIn, CardPatch, CardsQueued, CardsView, Ok } from './types';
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

/** A change to a card's definition: the card is written again by the server, so the list, the layout and the arrangement are read again. */
function useCardChange<In>(bid: string, send: (input: In) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: send, onSuccess: () => changed(qc, bid, ['cards', 'overview']) });
}

const path = (bid: string, id: string) => `/bids/${bid}/cards/${encodeURIComponent(id)}`;

/** Add a card of the reader's own; it is written at once. */
export const useAddCard = (bid: string) => useCardChange(bid, (body: CardIn) => writeJson<Card>('POST', `/bids/${bid}/cards`, body));

/** Change a card's prompt (and an added card's title); it is written again. */
export const useEditCard = (bid: string) =>
  useCardChange(bid, ({ id, body }: { id: string; body: CardPatch }) => writeJson<Card>('PATCH', path(bid, id), body));

/** Put a system card back to the app's own prompt. */
export const useResetCard = (bid: string) => useCardChange(bid, (id: string) => writeJson<Card>('POST', `${path(bid, id)}/reset`));

/** Delete an added card and what was written for it. */
export const useDeleteCard = (bid: string) => useCardChange(bid, (id: string) => writeJson<Ok>('DELETE', path(bid, id)));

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
