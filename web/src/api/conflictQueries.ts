// The conflicts of a bid and answering one and taking the answer back.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import { changed } from './changed';
import { keys } from './queries';
import type { AnswerBody, Conflict } from './types';

/** `enabled` is false for a bid that has not been read: it has nothing to list yet. */
export const useConflicts = (bid: string, enabled = true) => useQuery({ queryKey: keys.conflicts(bid), enabled, queryFn: () => getJson<Conflict[]>(`/bids/${bid}/conflicts`) });

/** Several picks and/or own words. A refusal (400, or 409 for picks that clash) arrives as an `ApiError` with the server's sentence. */
export function useAnswer(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; body: AnswerBody }) => writeJson<Conflict>('POST', `/bids/${bid}/conflicts/${encodeURIComponent(v.id)}/answer`, v.body),
    onSuccess: () => changed(qc, bid),
  });
}

export function useReopen(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => writeJson<Conflict>('POST', `/bids/${bid}/conflicts/${encodeURIComponent(id)}/reopen`),
    onSuccess: () => changed(qc, bid),
  });
}
