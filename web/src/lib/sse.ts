import type { ChatEvent } from './chatEvents';

/**
 * Incremental parser for a text/event-stream body. Feed it chunks as they arrive
 * (events may be split across chunks); it returns the complete events found so far.
 * Only `data:` lines are used; each event's data lines are joined and parsed as JSON.
 * Events that are not valid JSON are skipped.
 */
export class SseParser<E extends { type: string } = ChatEvent> {
  private buffer = '';

  push(chunk: string): E[] {
    this.buffer += chunk;
    // Normalise line endings, then split on blank lines.
    this.buffer = this.buffer.replace(/\r\n?/g, '\n');
    const out: E[] = [];
    let idx: number;
    while ((idx = this.buffer.indexOf('\n\n')) !== -1) {
      const raw = this.buffer.slice(0, idx);
      this.buffer = this.buffer.slice(idx + 2);
      const ev = parseEvent<E>(raw);
      if (ev) out.push(ev);
    }
    return out;
  }

  /** Call at end of stream: a final event with no trailing blank line is still parsed. */
  flush(): E[] {
    const raw = this.buffer;
    this.buffer = '';
    const ev = raw.trim() ? parseEvent<E>(raw) : null;
    return ev ? [ev] : [];
  }
}

function parseEvent<E extends { type: string }>(raw: string): E | null {
  const data: string[] = [];
  for (const line of raw.split('\n')) {
    if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''));
  }
  if (!data.length) return null;
  try {
    const value = JSON.parse(data.join('\n'));
    return value && typeof value.type === 'string' ? (value as E) : null;
  } catch {
    return null;
  }
}

/** Read a response body as events, calling `onEvent` for each as it completes. */
export async function readEventStream<E extends { type: string } = ChatEvent>(body: ReadableStream<Uint8Array>, onEvent: (e: E) => void): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser<E>();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const ev of parser.push(decoder.decode(value, { stream: true }))) onEvent(ev);
  }
  for (const ev of parser.push(decoder.decode())) onEvent(ev);
  for (const ev of parser.flush()) onEvent(ev);
}
