// What the Developer page reads: the run report and the chat log.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { eventsOf, readReport } from './blobs';
import { getJson, writeJson } from './http';
import { keys } from './queries';
import type { ChatTiming, DevReport, SessionDeleted, SessionDetail, SessionRow } from './types';

export const useReport = (bid: string) => useQuery({ queryKey: keys.report(bid), queryFn: async () => readReport(await getJson<DevReport>(`/bids/${bid}/report`)) });

export const useSessions = (bid: string) => useQuery({ queryKey: keys.sessions(bid), queryFn: () => getJson<SessionRow[]>(`/bids/${bid}/chat/sessions`) });

export const useSession = (bid: string, sessionId: string) =>
  useQuery({
    queryKey: keys.session(bid, sessionId), enabled: sessionId !== '',
    queryFn: async () => eventsOf(await getJson<SessionDetail>(`/bids/${bid}/chat/sessions/${encodeURIComponent(sessionId)}`)),
  });

/** Where the chat's time went: one session with its turns, or the bid's sessions combined when no id is given. */
export const useChatTiming = (bid: string, sessionId = '') =>
  useQuery({
    queryKey: keys.timing(bid, sessionId),
    queryFn: () => getJson<ChatTiming>(`/bids/${bid}/chat/timing${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''}`),
  });

/** Delete one session's log, or every session's when no id is given. A deleted current session also clears the chat. */
export function useDeleteSessions(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId?: string) =>
      writeJson<SessionDeleted>('DELETE', sessionId ? `/bids/${bid}/chat/sessions/${encodeURIComponent(sessionId)}` : `/bids/${bid}/chat/sessions`),
    onSuccess: () => Promise.all([qc.invalidateQueries({ queryKey: keys.sessions(bid) }), qc.invalidateQueries({ queryKey: keys.chat(bid) })]),
  });
}
