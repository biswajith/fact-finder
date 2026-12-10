// @vitest-environment happy-dom
import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useCardStream } from './useCardStream';
import { keys } from '../api/queries';
import { renderHook, testClient } from '../test/render';
import { eventStream } from '../test/sse';

afterEach(() => vi.unstubAllGlobals());

function stubStream() {
  const opened: { signal: AbortSignal | null | undefined; feed: ReturnType<typeof eventStream> }[] = [];
  const fn = vi.fn(async (_url: string, init?: RequestInit) => {
    const feed = eventStream(init?.signal);
    opened.push({ signal: init?.signal, feed });
    return new Response(feed.body, { status: 200 });
  });
  vi.stubGlobal('fetch', fn);
  return { opened, fn };
}

const run = (event: object) => ({ type: 'event', card_id: 'k1', run_id: 'r1', event });
const invalidated = (spy: { mock: { calls: unknown[][] } }): unknown[] =>
  spy.mock.calls.map((c) => (c[0] as { queryKey: unknown }).queryKey);

async function start(busy: boolean) {
  const qc = testClient();
  const spy = vi.spyOn(qc, 'invalidateQueries');
  const h = await renderHook((busy: boolean) => useCardStream('b', busy), busy, qc);
  return { ...h, spy };
}

describe('useCardStream', () => {
  it('no stream is opened while no card is being written', async () => {
    const { fn } = stubStream();
    const { result } = await start(false);
    expect(fn).not.toHaveBeenCalled();
    expect(result.current).toEqual({});
  });

  it('a busy list opens the stream; a card event reloads the cards, a run event is shown live', async () => {
    const { opened, fn } = stubStream();
    const { result, spy } = await start(true);
    expect(fn.mock.calls[0][0]).toBe('/api/bids/b/overview/stream');
    await act(async () => { opened[0].feed.send(run({ type: 'text', delta: 'Hi' })); });
    expect(result.current!.k1.pending.text).toBe('Hi');
    spy.mockClear();
    await act(async () => { opened[0].feed.send({ type: 'card', card_id: 'k1', state: 'done', reason: '' }); });
    expect(invalidated(spy)).toContainEqual(keys.cards('b'));
    expect(result.current!.k1).toBeUndefined();
  });

  it('a card run that changed data reloads only what it names', async () => {
    const { opened } = stubStream();
    const { spy } = await start(true);
    spy.mockClear();
    await act(async () => { opened[0].feed.send(run({ type: 'changed', what: ['outlines'] })); });
    const seen = invalidated(spy);
    expect(seen).toContainEqual(['bid', 'b', 'outline']);
    expect(seen).toContainEqual(keys.bids);
    expect(seen).not.toContainEqual(['bid', 'b', 'facts']);
    expect(seen).not.toContainEqual(keys.cards('b'));
  });

  it('when the server ends the stream the live runs clear and the cards are read again', async () => {
    const { opened } = stubStream();
    const { result, spy } = await start(true);
    await act(async () => { opened[0].feed.send(run({ type: 'text', delta: 'Hi' })); });
    expect(result.current!.k1).toBeDefined();
    spy.mockClear();
    await act(async () => { opened[0].feed.end(); });
    expect(result.current).toEqual({});
    expect(invalidated(spy)).toContainEqual(keys.cards('b'));
  });

  it('when the list is no longer busy the stream is aborted and nothing is reloaded', async () => {
    const { opened } = stubStream();
    const { result, spy, rerender } = await start(true);
    await act(async () => { opened[0].feed.send(run({ type: 'text', delta: 'Hi' })); });
    spy.mockClear();
    await rerender(false);
    expect(opened[0].signal?.aborted).toBe(true);
    expect(result.current).toEqual({});
    expect(spy).not.toHaveBeenCalled();
  });
});
