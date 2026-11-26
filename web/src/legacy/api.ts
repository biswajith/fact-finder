import { SseParser } from './sse';
import { factsListQuery } from './factsQuery';
import type {
  Bid, BidDocument, BidDocumentPatch, BidLines, BidPatch, BidPlan, BidSummary,
  ChatEvent, ChatMessage, ChatSession, ChatSessionDetail, Conflict, CorrectionEntry, ExtractJob, Fact,
  FactItem, FactPatch, FactsListFilters, FactsListResponse, FactsResponse, NewFact, OverviewResponse,
  Report, ResolveBody, RunInfo, RunsTableRow, Status, SummariesResponse, TimelineRow, ViewName,
} from './types';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const q = (params: Record<string, string | number | boolean | undefined>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined) s.set(k, String(v));
  return s.toString();
};

async function errorFrom(res: Response): Promise<ApiError> {
  let msg = `${res.status} ${res.statusText}`;
  try {
    const body = await res.json();
    if (body && typeof body.detail === 'string') msg = body.detail;
  } catch {
    /* keep the status line */
  }
  return new ApiError(msg, res.status);
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  return send<T>(method, path, body === undefined ? undefined : JSON.stringify(body),
    body === undefined ? undefined : 'application/json', signal);
}

async function send<T>(method: string, path: string, body?: BodyInit, contentType?: string, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      signal,
      headers: contentType ? { 'Content-Type': contentType } : undefined,
      body,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError('Cannot reach the server. Is it running?', 0);
  }
  if (!res.ok) throw await errorFrom(res);
  return (await res.json()) as T;
}

const enc = encodeURIComponent;

// ---- TEMPORARY ADAPTER (phase 5) ----
// The old UI still speaks the old calls (`run` = "_bids/<bid>", /api/facts, /api/corrections ...). Each call below maps to its new
// bid-scoped route, with a few field renames. Phase 6 replaces this file with calls on the generated types (api.gen.ts).

const bidOf = (run: string) => enc(run.replace(/^_bids\//, ''));
const under = (run: string, path: string) => `/bids/${bidOf(run)}${path}`;
const NO_PAGING = 100000;

interface NewFactsList {
  total: number;
  by_category: Record<string, number>;
  pages: number;
  documents: FactsResponse['documents'];
  items: { kind: FactItem['kind']; facts: Fact[] }[];
}

export const getStatus = () => request<Status>('GET', '/status');
export const getRuns = async (): Promise<RunInfo[]> => {
  const bids = await request<BidSummary[]>('GET', '/bids');
  return bids.filter((b) => b.run).map((b) => ({
    run: b.run, doc_id: b.bid_id, run_id: 'bid', facts: b.facts, modified: b.modified, has_pdf: b.documents > 0,
    corrections: 0, kind: 'bid' as const, name: b.name || b.bid_id, documents: b.documents,
  }));
};

export const getFacts = async (run: string, includeDeleted = true): Promise<FactsResponse> => {
  const r = await request<NewFactsList>('GET', under(run, `/facts?${q({ limit: NO_PAGING, include_deleted: includeDeleted ? 1 : undefined })}`));
  return { doc_id: bidOf(run), run_id: 'bid', pages: r.pages, facts: r.items.flatMap((i) => i.facts), documents: r.documents };
};
export const addFact = (run: string, body: NewFact) => request<Fact>('POST', under(run, '/facts'), body);
export const patchFact = (run: string, factId: string, body: FactPatch) =>
  request<Fact>('PATCH', under(run, `/facts/${enc(factId)}`), body);
export const deleteFact = (run: string, factId: string, reason?: string) =>
  request<{ ok: true }>('DELETE', under(run, `/facts/${enc(factId)}`), reason ? { reason } : undefined);
export const restoreFact = (run: string, factId: string) => request<Fact>('POST', under(run, `/facts/${enc(factId)}/restore`));

export const getCorrections = (run: string) => request<CorrectionEntry[]>('GET', under(run, '/changes'));
export const undoCorrection = (run: string, id: string) => request<{ ok: true }>('POST', under(run, `/changes/${enc(id)}/undo`));

export const getConflicts = (run: string) => request<Conflict[]>('GET', under(run, '/conflicts'));
export const resolveConflict = (run: string, id: string, body: ResolveBody) =>
  request<Conflict>('POST', under(run, `/conflicts/${enc(id)}/resolve`), body);
export const reopenConflict = (run: string, id: string) => request<Conflict>('POST', under(run, `/conflicts/${enc(id)}/reopen`));

export const getSummaries = (run: string, signal?: AbortSignal) =>
  request<SummariesResponse>('GET', under(run, '/summaries'), undefined, signal);
export const generateSummaries = (run: string, sections?: string[]) =>
  request<SummariesResponse>('POST', under(run, '/summaries/generate'), sections ? { sections } : {});

export const getOverview = (run: string, view: ViewName, signal?: AbortSignal) =>
  request<OverviewResponse>('GET', under(run, `/overview?${q({ view })}`), undefined, signal);

/** The list query without its `run`, which is the path now. */
const filterQuery = (run: string, filters: FactsListFilters) => {
  const s = new URLSearchParams(factsListQuery(run, filters));
  s.delete('run');
  return s;
};
export const getFactsList = async (run: string, filters: FactsListFilters, signal?: AbortSignal): Promise<FactsListResponse> => {
  const s = filterQuery(run, filters);
  s.set('limit', String(NO_PAGING));
  const r = await request<NewFactsList>('GET', under(run, `/facts?${s}`), undefined, signal);
  return { total: r.total, by_category: r.by_category, items: r.items.map((i) => ({ kind: i.kind, fact_ids: i.facts.map((f) => f.fact_id) })) };
};
/** Link target for the "Download CSV" button: the same filters as the list. `external` leaves out internal sources. */
export const factsCsvUrl = (run: string, filters: FactsListFilters, audience?: 'external') =>
  `/api${under(run, `/facts.csv?${filterQuery(run, filters)}${audience ? `&audience=${audience}` : ''}`)}`;

export const getReport = async (run: string, signal?: AbortSignal): Promise<Report> =>
  (await request<{ build: Report | null }>('GET', under(run, '/report'), undefined, signal)).build ?? {};
/** The runs table was deleted with the runs; the old report page shows an empty one. */
export const getRunsTable = async (_signal?: AbortSignal): Promise<RunsTableRow[]> => [];
export const getTimeline = (run: string, factIds: string[], signal?: AbortSignal) =>
  request<{ rows: TimelineRow[] }>('GET', under(run, `/timeline?${q({ fact_ids: factIds.join(',') })}`), undefined, signal);

// ---- Bids ----

export const getBids = () => request<BidSummary[]>('GET', '/bids');
export const createBid = (body: { name: string; deal_id?: string; customer?: string; due?: string | null }) => request<Bid>('POST', '/bids', body);
export const getBid = (bid: string, signal?: AbortSignal) => request<Bid>('GET', `/bids/${enc(bid)}`, undefined, signal);
export const patchBid = (bid: string, body: BidPatch) => request<Bid>('PATCH', `/bids/${enc(bid)}`, body);
/** The raw file is the body; the server reads the type from the name. */
export const uploadBidDocument = (bid: string, file: File) =>
  send<BidDocument>('POST', `/bids/${enc(bid)}/documents?${q({ name: file.name })}`, file, 'application/octet-stream');
export const patchBidDocument = (bid: string, no: number, body: BidDocumentPatch) =>
  request<BidDocument>('PATCH', `/bids/${enc(bid)}/documents/${no}`, body);
/** Ask the model again who is on which side of a call; the document entry comes back. */
export const suggestBidSpeakers = (bid: string, no: number) =>
  request<BidDocument>('POST', `/bids/${enc(bid)}/documents/${no}/speakers/suggest`, {});
/** The lines of a call in order, with who speaks each. Only a call has them (else a 400). */
export const getBidDocumentLines = (bid: string, no: number, limit?: number, signal?: AbortSignal) =>
  request<BidLines>('GET', `/bids/${enc(bid)}/documents/${no}/lines${limit === undefined ? '' : `?${q({ limit })}`}`, undefined, signal);
export const deleteBidDocument = (bid: string, no: number) =>
  request<{ ok: true }>('DELETE', `/bids/${enc(bid)}/documents/${no}`);
export const planBid = (bid: string, votes?: number, signal?: AbortSignal) =>
  request<BidPlan>('POST', `/bids/${enc(bid)}/plan`, votes === undefined ? {} : { votes }, signal);
export const processBid = (bid: string, body: { votes?: number; model?: string } = {}) =>
  request<{ job_id: string }>('POST', `/bids/${enc(bid)}/process`, { ...body, confirm: true });
export const getExtractJob = (jobId: string) => request<ExtractJob>('GET', `/jobs/${enc(jobId)}`);

/** The page of the document numbered `docNo` (its `no`), with the words the fact cites on it highlighted. */
export const pageImageUrl = (run: string, page: number, factId: string, docNo: number) =>
  `/api${under(run, `/documents/${docNo}/pages/${page}.png?${q({ fact_id: factId })}`)}`;

// ---- Relations and groups of a bid ----

export const rejectRelation = (run: string, rid: string) => request<{ ok: true }>('POST', under(run, `/relations/${enc(rid)}/reject`));
export const ungroup = (run: string, gid: string) => request<{ ok: true }>('POST', under(run, `/groups/${enc(gid)}/ungroup`));

export const getChat = (run: string) => request<ChatMessage[]>('GET', under(run, '/chat'));
export const clearChat = (run: string) => request<{ ok: true }>('DELETE', under(run, '/chat'));
export const getChatSessions = (run: string) => request<ChatSession[]>('GET', under(run, '/chat/sessions'));
export const getChatSession = (run: string, sessionId: string) =>
  request<ChatSessionDetail>('GET', under(run, `/chat/sessions/${enc(sessionId)}`));
export interface DeletedSessions { ok: true; deleted: string[]; chat_cleared: boolean }
export const deleteChatSession = (run: string, sessionId: string) =>
  request<DeletedSessions>('DELETE', under(run, `/chat/sessions/${enc(sessionId)}`));
export const deleteChatSessions = (run: string) => request<DeletedSessions>('DELETE', under(run, '/chat/sessions'));

/**
 * Send a chat message and read the text/event-stream response. `onEvent` is called for
 * each event as it arrives. Resolves when the stream ends; rejects with ApiError on a
 * non-2xx response or a network failure.
 */
export async function streamChat(
  run: string,
  message: string,
  onEvent: (e: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`/api${under(run, '/chat')}`, {
      method: 'POST',
      signal,
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ message }),
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError('Cannot reach the server. Is it running?', 0);
  }
  if (!res.ok) throw await errorFrom(res);
  if (!res.body) throw new ApiError('The server sent no stream.', 0);
  await readEventStream(res.body, onEvent);
}

export async function readEventStream(body: ReadableStream<Uint8Array>, onEvent: (e: ChatEvent) => void) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const ev of parser.push(decoder.decode(value, { stream: true }))) onEvent(ev);
  }
  for (const ev of parser.push(decoder.decode())) onEvent(ev);
  for (const ev of parser.flush()) onEvent(ev);
}
