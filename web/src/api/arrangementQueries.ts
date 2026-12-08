// How the assistant laid out the bid's Overview: what it says, and the writes that change the reading of it.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { changed } from './changed';
import { getJson, writeJson } from './http';
import type { OverviewArrangement } from './types';

/** Under the Overview's prefix, so a write or a chat turn that changes the Overview reads it again (see changed.ts). */
export const arrangementKey = (bid: string) => ['bid', bid, 'overview', 'arrangement'] as const;

const PATH = (bid: string) => `/bids/${bid}/overview`;

export const useArrangement = (bid: string) =>
  useQuery({ queryKey: arrangementKey(bid), queryFn: () => getJson<OverviewArrangement>(`${PATH(bid)}/arrangement`) });

/** A write that answers with the arrangement: it is shown at once, and what the Overview draws from it is read again. */
function useArrangementWrite<V>(bid: string, send: (v: V) => Promise<OverviewArrangement>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: (view) => { qc.setQueryData(arrangementKey(bid), view); return changed(qc, bid, ['overview', 'widgets', 'changes', 'summaries']); },
  });
}

/** Read the Overview as another role (409 once the reader arranged it). */
export const useSetRole = (bid: string) =>
  useArrangementWrite(bid, (role: string) => writeJson<OverviewArrangement>('PUT', `${PATH(bid)}/arrangement/role`, { role }));

/** Show the standard Overview, or the assistant's layout again. */
export const useSetStandard = (bid: string) =>
  useArrangementWrite(bid, (standard: boolean) => writeJson<OverviewArrangement>('PUT', `${PATH(bid)}/arrangement/standard`, { standard }));

/** Accept or decline one of the assistant's suggestions. */
export const useAnswerSuggestion = (bid: string) =>
  useArrangementWrite(bid, (a: { id: string; accept: boolean }) =>
    writeJson<OverviewArrangement>('POST', `${PATH(bid)}/arrangement/suggestions/${encodeURIComponent(a.id)}`, { accept: a.accept }));

/** Lay the Overview out now (a model call: 400 without a key, 409 while reading or once arranged). */
export const useArrange = (bid: string) =>
  useArrangementWrite(bid, () => writeJson<OverviewArrangement>('POST', `${PATH(bid)}/arrange`));
