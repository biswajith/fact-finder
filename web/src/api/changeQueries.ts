// The activity feed of a bid and undoing one change.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import { changed } from './changed';
import { keys } from './queries';
import type { Change } from './types';

/** `enabled` is false for a bid that has not been read: it has nothing to list yet. */
export const useChanges = (bid: string, enabled = true) => useQuery({ queryKey: keys.changes(bid), enabled, queryFn: () => getJson<Change[]>(`/bids/${bid}/changes`) });

export function useUndo(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => writeJson<{ ok: boolean }>('POST', `/bids/${bid}/changes/${encodeURIComponent(id)}/undo`),
    onSuccess: () => changed(qc, bid),
  });
}
