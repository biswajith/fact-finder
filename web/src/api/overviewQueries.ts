// What the Overview reads: the written summaries, the counts for one view of the facts, and dates for the chat's timelines.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { asSummaries, asTimeline } from './blobs';
import { changed } from './changed';
import { getJson, writeJson } from './http';
import { keys } from './queries';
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
