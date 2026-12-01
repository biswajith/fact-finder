// The compliance matrix of a bid: reading it, drafting it with the model, and the team's decisions.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import type { MatrixDecision, MatrixView } from './types';

export const matrixKey = (bid: string) => ['bid', bid, 'matrix'] as const;

export const useMatrix = (bid: string) => useQuery({ queryKey: matrixKey(bid), queryFn: () => getJson<MatrixView>(`/bids/${bid}/matrix`) });

/** Ask the model for what is missing (everything with `fresh`). Spends tokens; the view's plan says how many calls. */
export function useDraftMatrix(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fresh: boolean) => writeJson<MatrixView>('POST', `/bids/${bid}/matrix/draft`, { fresh }),
    onSuccess: (v) => qc.setQueryData(matrixKey(bid), v),
  });
}

/** One team decision; it shows on the Changes page, where it can be undone. */
export function useDecide(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (d: MatrixDecision) => writeJson<MatrixView>('POST', `/bids/${bid}/matrix/decide`, d),
    onSuccess: (v) => {
      qc.setQueryData(matrixKey(bid), v);
      return qc.invalidateQueries({ queryKey: ['bid', bid, 'changes'] });
    },
  });
}
