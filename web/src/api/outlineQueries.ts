// The bid's latest response outline, as the outline page draws it, and clearing the bid's outlines.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeNothing } from './http';
import { isGone, keys } from './queries';
import type { OutlinePage } from './types';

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
