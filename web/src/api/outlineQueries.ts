// The bid's latest response outline, as the outline page draws it, and clearing the bid's outlines.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson, writeNothing } from './http';
import { isGone, keys } from './queries';
import type { OutlinePage, OutlinePlanningInput } from './types';

/** The latest outline in full; null when no outline has been made for the bid (the server says 404). It is read again when a chat turn ends. */
export const useLatestOutline = (bid: string) =>
  useQuery({
    queryKey: keys.outlinePage(bid),
    queryFn: async (): Promise<OutlinePage | null> => {
      try {
        return await getJson<OutlinePage>(`/bids/${bid}/outline`);
      } catch (e) {
        if (isGone(e)) return null;
        throw e;
      }
    },
  });

/** Removes every stored outline of the bid (with its answers and instructions); the page then shows the bid as having none, and the
 *  chat's outline cards say the outline was cleared. */
export function useClearOutline(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => writeNothing('DELETE', `/bids/${bid}/outline`),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.outlines(bid) }),
  });
}

/** Sets owner, reviewer, pages (`budget`), draft due date and status on many sections of the latest outline in one call, all or nothing
 *  (`whole` and `sending` take an owner only; an empty value clears a field). The outline is changed in place, no run: the page
 *  comes back, and the outline's cached reads are fetched again. A wrong value is a 400 with what is wrong. */
export function useSetOutlinePlanning(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: OutlinePlanningInput) => writeJson<OutlinePage>('POST', `/bids/${bid}/outline/planning`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.outlines(bid) }),
  });
}
