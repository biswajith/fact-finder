// The facts of a bid: the filtered list, one fact, and the writes on a fact.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import { changed } from './changed';
import { keys } from './queries';
import type { CheckedFact, Fact, FactList, FactPatch, NewFact } from './types';

export const useFacts = (bid: string, query: string) =>
  useQuery({ queryKey: keys.factList(bid, query), queryFn: () => getJson<FactList>(`/bids/${bid}/facts?${query}`), placeholderData: keepPreviousData });

/** The documents the facts come from (with whether each has a PDF to show pages of): the list's own answer, asked for one item. */
export const useFactDocuments = (bid: string) =>
  useQuery({
    queryKey: [...keys.facts(bid), 'documents'] as const,
    queryFn: async () => (await getJson<FactList>(`/bids/${bid}/facts?limit=1`)).documents,
  });

/** One fact with what the list leaves out (its links, readings and edits); an empty id asks for nothing. */
export const useFact = (bid: string, factId: string) =>
  useQuery({ queryKey: keys.fact(bid, factId), enabled: factId !== '', queryFn: () => getJson<Fact>(`/bids/${bid}/facts/${encodeURIComponent(factId)}`) });

/** The address of the CSV of the same list; `external` leaves out what only an internal document says. */
export const factsCsvUrl = (bid: string, query: string, audience: 'team' | 'external'): string => `/api/bids/${bid}/facts.csv?${query}&audience=${audience}`;

function useFactWrite<V, R>(bid: string, send: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: send, onSuccess: () => changed(qc, bid) });
}

export const usePatchFact = (bid: string) =>
  useFactWrite(bid, (v: { factId: string; patch: FactPatch }) => writeJson<CheckedFact>('PATCH', `/bids/${bid}/facts/${encodeURIComponent(v.factId)}`, v.patch));

export const useDeleteFact = (bid: string) =>
  useFactWrite(bid, (v: { factId: string; reason?: string }) =>
    writeJson<{ ok: boolean }>('DELETE', `/bids/${bid}/facts/${encodeURIComponent(v.factId)}`, v.reason ? { reason: v.reason } : undefined));

export const useRestoreFact = (bid: string) =>
  useFactWrite(bid, (factId: string) => writeJson<Fact>('POST', `/bids/${bid}/facts/${encodeURIComponent(factId)}/restore`));

export const useAddFact = (bid: string) => useFactWrite(bid, (body: NewFact) => writeJson<CheckedFact>('POST', `/bids/${bid}/facts`, body));

export const useRejectRelation = (bid: string) =>
  useFactWrite(bid, (rid: string) => writeJson<{ ok: boolean }>('POST', `/bids/${bid}/relations/${encodeURIComponent(rid)}/reject`));

export const useUngroup = (bid: string) =>
  useFactWrite(bid, (gid: string) => writeJson<{ ok: boolean }>('POST', `/bids/${bid}/groups/${encodeURIComponent(gid)}/ungroup`));
