// What the Overview reads: the written summaries, the counts for one view of the facts, and dates for the chat's timelines.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { asSummaries, asTimeline } from './blobs';
import { arrangementKey } from './arrangementQueries';
import { changed } from './changed';
import { getJson, writeJson } from './http';
import { keys } from './queries';
import { toBody, type Layout } from '../lib/overviewLayout';
import type { Overview } from './types';

const POLL_MS = 2500;

/** The summaries, asked again every few seconds while the server is writing one. */
export function useSummaries(bid: string) {
  return useQuery({
    queryKey: keys.summaries(bid),
    queryFn: async () => asSummaries(await getJson(`/bids/${bid}/summaries`)),
    refetchInterval: (q) => (q.state.data?.updating || q.state.data?.sections.some((s) => s.updating) ? POLL_MS : false),
  });
}

export const useOverview = (bid: string, view: string) =>
  useQuery({ queryKey: keys.overview(bid, view), queryFn: () => getJson<Overview>(`/bids/${bid}/overview?view=${encodeURIComponent(view)}`) });

/** Ask the server to write sections again (all when none are named); it writes them in the background. */
export function useGenerate(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sections?: string[]) => writeJson('POST', `/bids/${bid}/summaries/generate`, sections ? { sections } : {}),
    onSuccess: () => changed(qc, bid, ['summaries']),
  });
}

/** The dates of the named facts in time order (at most twelve). */
export const useTimeline = (bid: string, factIds: string[]) =>
  useQuery({
    queryKey: keys.timeline(bid, factIds.join(',')), enabled: factIds.length > 0,
    queryFn: async () => asTimeline(await getJson(`/bids/${bid}/timeline?fact_ids=${factIds.join(',')}`)),
  });

/** How the bid's Overview is laid out; a bid with no layout of its own gets the default (`saved` is false). */
export type OverviewLayout = Layout & { saved: boolean };

export const useOverviewLayout = (bid: string) =>
  useQuery({ queryKey: keys.overviewLayout(bid), queryFn: () => getJson<OverviewLayout>(`/bids/${bid}/overview/layout`) });

/** Save a layout, shown at once; if the server refuses it the page goes back to what the server has. Null resets it. */
export function useSaveLayout(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    scope: { id: `overview-layout-${bid}` }, // one save at a time, in the order made: a slow one never lands after a later one
    mutationFn: (l: Layout | null) => (l ? writeJson<OverviewLayout>('PUT', `/bids/${bid}/overview/layout`, toBody(l))
      : writeJson<OverviewLayout>('DELETE', `/bids/${bid}/overview/layout`)),
    onMutate: (l) => { if (l) qc.setQueryData<OverviewLayout>(keys.overviewLayout(bid), { ...toBody(l), saved: true }); },
    onSuccess: (saved) => { qc.setQueryData(keys.overviewLayout(bid), saved); void qc.invalidateQueries({ queryKey: arrangementKey(bid) }); }, // a layout the reader saved is theirs: the bar says so
    onError: () => qc.invalidateQueries({ queryKey: keys.overviewLayout(bid) }),
  });
}
