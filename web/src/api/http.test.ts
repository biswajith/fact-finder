import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, getJson, openStream } from './http';

const UNREACHABLE = 'Cannot reach the server. Is it running?';
const stub = (impl: () => Promise<Response>) => {
  const fn = vi.fn(impl);
  vi.stubGlobal('fetch', fn);
  return fn;
};
const caught = async (p: Promise<unknown>): Promise<unknown> => p.then(() => undefined, (e: unknown) => e);

afterEach(() => vi.unstubAllGlobals());

describe('openStream', () => {
  it('posts the body as JSON and asks for an event stream', async () => {
    const fn = stub(async () => new Response('data: {}\n\n'));
    const ctl = new AbortController();
    await openStream('/bids/b/chat', ctl.signal, { message: 'hi' });
    const [url, init] = fn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/api/bids/b/chat');
    expect(init.method).toBe('POST');
    expect(init.headers).toEqual({ Accept: 'text/event-stream', 'Content-Type': 'application/json' });
    expect(init.body).toBe('{"message":"hi"}');
    expect(init.signal).toBe(ctl.signal);
  });

  it('a stream with no body to send is a GET with no Content-Type', async () => {
    const fn = stub(async () => new Response('data: {}\n\n'));
    await openStream('/bids/b/overview/stream', new AbortController().signal);
    const [, init] = fn.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.method).toBeUndefined();
    expect(init.body).toBeUndefined();
    expect(init.headers).toEqual({ Accept: 'text/event-stream' });
  });

  it("a refusal throws ApiError with the server's detail and status", async () => {
    stub(async () => new Response(JSON.stringify({ detail: 'a bid being read cannot be asked' }), { status: 409 }));
    const err = await caught(openStream('/bids/b/chat', new AbortController().signal, {}));
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ message: 'a bid being read cannot be asked', status: 409 });
  });

  it('an unreachable server throws the same words as getJson', async () => {
    stub(async () => { throw new TypeError('failed to fetch'); });
    const err = await caught(openStream('/x', new AbortController().signal));
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ message: UNREACHABLE, status: 0 });
    expect(await caught(getJson('/x'))).toMatchObject({ message: UNREACHABLE, status: 0 });
  });

  it('an abort is passed on, not turned into ApiError', async () => {
    stub(async () => { throw new DOMException('aborted', 'AbortError'); });
    const err = await caught(openStream('/x', new AbortController().signal));
    expect(err).not.toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ name: 'AbortError' });
  });

  it('a response with no body throws', async () => {
    stub(async () => new Response(null, { status: 200 }));
    expect(await caught(openStream('/x', new AbortController().signal))).toMatchObject({ message: 'The server sent no stream.', status: 0 });
  });
});
