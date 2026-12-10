// Test-only: a controllable event stream for a stubbed `fetch`.

/** A stream the test feeds event by event; it errors with AbortError when the request's signal aborts. */
export function eventStream(signal?: AbortSignal | null) {
  let ctrl: ReadableStreamDefaultController<Uint8Array> | null = null;
  const body = new ReadableStream<Uint8Array>({ start(c) { ctrl = c; } });
  signal?.addEventListener('abort', () => ctrl?.error(new DOMException('aborted', 'AbortError')));
  const enc = new TextEncoder();
  return {
    body,
    send: (e: object) => ctrl?.enqueue(enc.encode(`data: ${JSON.stringify(e)}\n\n`)),
    end: () => ctrl?.close(),
  };
}
