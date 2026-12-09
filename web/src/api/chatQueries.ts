// The chat of a bid: its stored messages, clearing it, and sending a message (a stream of events).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { asChat } from './blobs';
import type { Calendar } from './blobs';
import { ApiError, getJson, messageOf, writeJson } from './http';
import { isGone, keys } from './queries';
import type { ChatEvent, Pick } from '../lib/chatEvents';
import type { Chart, OutlineOut, Writeup, WrittenTable } from './types';
import { readEventStream } from '../lib/sse';

export const useChat = (bid: string) => useQuery({ queryKey: keys.chat(bid), queryFn: async () => asChat(await getJson(`/bids/${bid}/chat`)) });

export function useClearChat(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => writeJson<{ ok: boolean }>('DELETE', `/bids/${bid}/chat`),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.chat(bid) }),
  });
}

/** Send one message (with the `pick` it makes on a card, if it does) and call `onEvent` for each event of the reply as it arrives. Resolves when the stream ends. */
export async function streamChat(bid: string, message: string, pick: Pick | undefined, onEvent: (e: ChatEvent) => void, signal: AbortSignal): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`/api/bids/${bid}/chat`, {
      method: 'POST', signal,
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ message, ...pick }),
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError('Cannot reach the server. Is it running?', 0);
  }
  if (!res.ok) throw new ApiError(await messageOf(res), res.status);
  if (!res.body) throw new ApiError('The server sent no stream.', 0);
  await readEventStream(res.body, onEvent);
}

/** A summary the chat wrote, as the server checked and stored it (DECISIONS 9.36). A stored write-up never changes. */
export const useWriteup = (bid: string, writeupId: string, enabled = true) =>
  useQuery({ queryKey: keys.writeup(bid, writeupId), queryFn: () => getJson<Writeup>(`/bids/${bid}/chat/writeups/${writeupId}`), staleTime: Infinity, enabled });

/** A table written for an Overview widget, as the server checked and stored it. A stored table never changes. */
export const useTable = (bid: string, tableId: string, enabled = true) =>
  useQuery({ queryKey: keys.writtenTable(bid, tableId), queryFn: () => getJson<WrittenTable>(`/bids/${bid}/chat/tables/${tableId}`), staleTime: Infinity, enabled });

/** A chart the chat drew, as the server checked and stored it (DECISIONS 9.37). A stored chart never changes. */
export const useChart = (bid: string, chartId: string) =>
  useQuery({ queryKey: keys.chart(bid, chartId), queryFn: () => getJson<Chart>(`/bids/${bid}/chat/charts/${chartId}`), staleTime: Infinity });

/** A calendar the chat made, as the server stored it. A stored calendar never changes. */
export const useCalendar = (bid: string, calendarId: string) =>
  useQuery({ queryKey: keys.calendar(bid, calendarId), queryFn: () => getJson<Calendar>(`/bids/${bid}/chat/calendars/${calendarId}`), staleTime: Infinity });

/** Where the calendar's .ics file is downloaded from. */
export const calendarFileUrl = (bid: string, calendarId: string): string => `/api/bids/${bid}/chat/calendars/${calendarId}/file`;
export const tableFileUrl = (bid: string, tableId: string): string => `/api/bids/${bid}/chat/tables/${tableId}/file`;

/** A response outline the chat built, as the server stored it. Its parts never change, but whether its questions can still be answered does: it is refetched when a chat turn ends. */
/** One stored outline; null when it is gone (the bid's outlines were cleared). */
export const useOutline = (bid: string, outlineId: string) =>
  useQuery({
    queryKey: keys.outline(bid, outlineId),
    queryFn: async (): Promise<OutlineOut | null> => {
      try {
        return await getJson<OutlineOut>(`/bids/${bid}/chat/outlines/${outlineId}`);
      } catch (e) {
        if (isGone(e)) return null;
        throw e;
      }
    },
  });

/** Where the outline's Markdown file is downloaded from. */
export const outlineFileUrl = (bid: string, outlineId: string): string => `/api/bids/${bid}/chat/outlines/${outlineId}/outline.md`;
