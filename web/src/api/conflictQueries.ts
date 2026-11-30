// The conflicts of a bid and the two ways to answer one.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import { changed } from './changed';
import { keys } from './queries';
import type { Conflict, ResolveBody } from './types';

/** `enabled` is false for a bid that has not been read: it has nothing to list yet. */
export const useConflicts = (bid: string, enabled = true) => useQuery({ queryKey: keys.conflicts(bid), enabled, queryFn: () => getJson<Conflict[]>(`/bids/${bid}/conflicts`) });

export function useResolve(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; body: ResolveBody }) => writeJson<Conflict>('POST', `/bids/${bid}/conflicts/${encodeURIComponent(v.id)}/resolve`, v.body),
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
