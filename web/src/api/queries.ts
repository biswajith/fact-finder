// Server state: one query for each thing a page reads, one mutation for each write. A write invalidates the queries it
// touches, so an edit costs its own request and the refetches of what changed.
import { useMemo } from 'react';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { rememberJob } from '../lib/wizard';
import { ApiError, getJson, uploadFile, writeJson } from './http';
import type { Bid, BidDocument, BidPatch, BidSummary, BriefingRow, DocumentPatch, Job, Labels, Lines, Plan, Status } from './types';

export const keys = {
  bids: ['bids'] as const,
  bid: (id: string) => ['bid', id] as const,
  briefing: (since: string) => ['briefing', since] as const,
  plan: (id: string, votes: number) => ['plan', id, votes] as const,
  job: (id: string) => ['job', id] as const,
  lines: (id: string, no: number) => ['lines', id, no] as const,
  status: ['status'] as const,
  labels: ['labels'] as const,
  // What a page reads of a bid sits under ['bid', id, ...], so one prefix reaches it all (see changed.ts).
  facts: (id: string) => ['bid', id, 'facts'] as const,
  factList: (id: string, query: string) => ['bid', id, 'facts', 'list', query] as const,
  fact: (id: string, factId: string) => ['bid', id, 'facts', 'one', factId] as const,
  conflicts: (id: string) => ['bid', id, 'conflicts'] as const,
  policy: (id: string) => ['bid', id, 'policy'] as const, // whether the company rules changed since the bid was checked
  values: (id: string) => ['bid', id, 'values'] as const,
  changes: (id: string) => ['bid', id, 'changes'] as const,
  overview: (id: string, view: string) => ['bid', id, 'overview', view] as const,
  overviewLayout: (id: string) => ['bid', id, 'overview-layout'] as const,
  matrix: (id: string) => ['bid', id, 'matrix'] as const,
  cards: (id: string) => ['bid', id, 'cards'] as const,
  timeline: (id: string, factIds: string) => ['bid', id, 'timeline', factIds] as const,
  chat: (id: string) => ['bid', id, 'chat'] as const,
  pictures: (id: string, no: number) => ['bid', id, 'pictures', no] as const,
  table: (id: string, no: number, unit: string) => ['bid', id, 'table', no, unit] as const,
  writeup: (id: string, writeupId: string) => ['bid', id, 'writeup', writeupId] as const,
  chart: (id: string, chartId: string) => ['bid', id, 'chart', chartId] as const,
  calendar: (id: string, calendarId: string) => ['bid', id, 'calendar', calendarId] as const,
  outline: (id: string, outlineId: string) => ['bid', id, 'outline', outlineId] as const,
  outlines: (id: string) => ['bid', id, 'outline'] as const,
  outlinePage: (id: string) => ['bid', id, 'outline', 'latest'] as const, // under `outlines`: read again when a chat turn ends
  writtenTable: (id: string, tableId: string) => ['bid', id, 'written-table', tableId] as const,
  report: (id: string) => ['bid', id, 'report'] as const,
  sessions: (id: string) => ['bid', id, 'sessions'] as const,
  session: (id: string, sessionId: string) => ['bid', id, 'sessions', sessionId] as const,
  timing: (id: string, sessionId: string) => ['bid', id, 'sessions', 'timing', sessionId] as const, // '' for the bid's sessions combined
};

export const useStatus = () => useQuery({ queryKey: keys.status, queryFn: () => getJson<Status>('/status') });
/** The server's words that never change while the app runs: the fact categories (in order) and the upload suffixes it reads. */
export const useLabels = () => useQuery({ queryKey: keys.labels, staleTime: Infinity, queryFn: () => getJson<Labels>('/labels') });
/** The server's names for the fact categories, by code; empty until the labels have loaded (a code then shows as itself). */
export const useCategoryNames = (): Record<string, string> => {
  const labels = useLabels().data;
  return useMemo(() => Object.fromEntries((labels?.categories ?? []).map((c) => [c.code, c.name])), [labels]);
};
export const useBids = () => useQuery({ queryKey: keys.bids, queryFn: () => getJson<BidSummary[]>('/bids') });
/** "Since your last visit": the lines the server builds from what is stored, from `since` (an ISO time) on. */
export const useBriefing = (since: string) => useQuery({ queryKey: keys.briefing(since), queryFn: () => getJson<BriefingRow[]>(`/briefing?since=${encodeURIComponent(since)}`) });
export const useBid = (id: string) => useQuery({ queryKey: keys.bid(id), queryFn: () => getJson<Bid>(`/bids/${id}`) });

/** What reading would cost for these documents at this accuracy: a calculation on the server, no model call. */
export function usePlan(id: string, votes: number, enabled: boolean) {
  return useQuery({
    queryKey: keys.plan(id, votes), enabled,
    queryFn: () => writeJson<Plan>('POST', `/bids/${id}/plan`, { votes }),
  });
}

/** The lines of a call with who speaks each; `enabled` is false until the call's speakers have been read. */
export function useLines(id: string, no: number, enabled: boolean) {
  return useQuery({ queryKey: keys.lines(id, no), enabled, queryFn: () => getJson<Lines>(`/bids/${id}/documents/${no}/lines?limit=400`) });
}

/** A job, asked again every second while it runs. The server keeps jobs in memory, so after a restart it no longer
 * knows one (404): that is not asked again. */
export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: keys.job(jobId ?? ''), enabled: jobId !== null,
    queryFn: () => getJson<Job>(`/jobs/${jobId}`),
    retry: (n, e) => !isGone(e) && n < 3,
    refetchInterval: (q) => (q.state.error || q.state.data?.status === 'done' || q.state.data?.status === 'failed' ? false : 1000),
  });
}

/** The server does not know the job (it was restarted, or the bid was made again under the same name). */
export const isGone = (e: unknown): boolean => e instanceof ApiError && e.status === 404;

/** What a change to a bid's documents or details touches: the bid, its estimate and the list of bids. */
function touched(qc: QueryClient, id: string): Promise<unknown> {
  return Promise.all([
    qc.invalidateQueries({ queryKey: keys.bid(id) }),
    qc.invalidateQueries({ queryKey: ['plan', id] }),
    qc.invalidateQueries({ queryKey: keys.bids }),
  ]);
}

export function useCreateBid() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; customer?: string; due?: string | null }) => writeJson<Bid>('POST', '/bids', body),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.bids }),
  });
}

/** Deletes a bid with its documents, facts and chat. The server refuses while the bid is being read. */
export function useDeleteBid() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => writeJson<{ ok: boolean }>('DELETE', `/bids/${id}`),
    onSuccess: (_, id) => {
      rememberJob(id, null); // a bid made again under this name must not find this one's reading
      qc.removeQueries({ queryKey: keys.bid(id) });
      return qc.invalidateQueries({ queryKey: keys.bids });
    },
  });
}

export function usePatchBid(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: BidPatch) => writeJson<Bid>('PATCH', `/bids/${id}`, body),
    onSuccess: () => touched(qc, id),
  });
}

/** Pins or unpins these bids (the bids list and the home page). */
export function usePinBids() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { ids: string[]; pinned: boolean }) => Promise.all(v.ids.map((id) => writeJson<Bid>('PATCH', `/bids/${id}`, { pinned: v.pinned } satisfies BidPatch))),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.bids }),
  });
}

export function useUpload(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => uploadFile<BidDocument>(`/bids/${id}/documents`, file),
    // Settled once the bid is read again, and no later: its "uploading" row goes as the document's own row comes. Waiting for
    // the list of bids too left both rows on the page for a moment.
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ['plan', id] });
      void qc.invalidateQueries({ queryKey: keys.bids });
      return qc.invalidateQueries({ queryKey: keys.bid(id) });
    },
  });
}

export function usePatchDocument(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { no: number; patch: DocumentPatch }) => writeJson<BidDocument>('PATCH', `/bids/${id}/documents/${v.no}`, v.patch),
    onSuccess: () => touched(qc, id),
  });
}

export function useRemoveDocument(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (no: number) => writeJson<{ ok: boolean }>('DELETE', `/bids/${id}/documents/${no}`),
    onSuccess: () => touched(qc, id),
  });
}

export function useStart(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (votes: number) => writeJson<{ job_id: string }>('POST', `/bids/${id}/process`, { confirm: true, votes }),
    onSuccess: () => touched(qc, id),
  });
}

/** Ask the model who speaks a call and on which side each person is. */
export function useSuggestSpeakers(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (no: number) => writeJson<BidDocument>('POST', `/bids/${id}/documents/${no}/speakers/suggest`),
    onSuccess: (_doc, no) => Promise.all([touched(qc, id), qc.invalidateQueries({ queryKey: keys.lines(id, no) })]),
  });
}
