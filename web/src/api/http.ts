// One way to call the API: JSON in, JSON out, and one kind of error (`ApiError`, its message is what the server said).

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = 'ApiError';
  }
}

export async function messageOf(res: Response): Promise<string> {
  try {
    const body: unknown = await res.json();
    if (body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string') return body.detail;
  } catch {
    /* no JSON body: keep the status line */
  }
  return `${res.status} ${res.statusText}`;
}

const UNREACHABLE = 'Cannot reach the server. Is it running?';

async function send(path: string, init: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw new ApiError(await messageOf(res), res.status);
  return res;
}

/** Opens a server-sent event stream: a POST of `body` as JSON when there is one, a GET otherwise. A refusal throws `ApiError` with
 *  the server's own words; an abort is passed on as it is. Resolves with the body to read (`readEventStream`). */
export async function openStream(path: string, signal: AbortSignal, body?: unknown): Promise<ReadableStream<Uint8Array>> {
  const headers: Record<string, string> = { Accept: 'text/event-stream' };
  const init: RequestInit = body === undefined ? { signal, headers }
    : { method: 'POST', signal, headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok) throw new ApiError(await messageOf(res), res.status);
  if (!res.body) throw new ApiError('The server sent no stream.', 0);
  return res.body;
}

export async function getJson<T>(path: string): Promise<T> {
  return (await (await send(path, {})).json()) as T;
}

export async function writeJson<T>(method: 'POST' | 'PATCH' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<T> {
  const init: RequestInit = body === undefined ? { method } : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  return (await (await send(path, init)).json()) as T;
}

/** A write the server answers with no body (204). */
export async function writeNothing(method: 'POST' | 'DELETE', path: string): Promise<void> {
  await send(path, { method });
}

/** A file as the raw body; the server reads its type from `name`. */
export async function uploadFile<T>(path: string, file: File): Promise<T> {
  const res = await send(`${path}?name=${encodeURIComponent(file.name)}`, { method: 'POST', body: file });
  return (await res.json()) as T;
}
