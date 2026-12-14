// @vitest-environment happy-dom
import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useChatStream } from './useChatStream';
import { keys } from '../api/queries';
import type { ChatMessage } from '../lib/chatEvents';
import { renderHook, testClient } from '../test/render';
import { eventStream } from '../test/sse';

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.removeItem('actingAs');
});

const answer: ChatMessage = { id: 'a1', role: 'assistant', at: '2026-01-01T00:00:00Z', text: 'Hello there' };

/** A fetch that answers every call with a live stream the test feeds; `streams[i].signal` is the signal of call i. */
function stubStreams() {
  const streams: { signal: AbortSignal | null | undefined; feed: ReturnType<typeof eventStream> }[] = [];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/company/rules')) return Response.json({ rules: [], approvers: [{ role: 'CFO', rules: 1 }] }); // the header's role needs the rules
    const feed = eventStream(init?.signal);
    streams.push({ signal: init?.signal, feed });
    return new Response(feed.body, { status: 200 });
  });
  vi.stubGlobal('fetch', fn);
  return { streams, fn };
}

const invalidated = (spy: { mock: { calls: unknown[][] } }): unknown[] =>
  spy.mock.calls.map((c) => (c[0] as { queryKey: unknown }).queryKey);

async function start(bid = 'b') {
  const qc = testClient();
  const spy = vi.spyOn(qc, 'invalidateQueries');
  const h = await renderHook((b: string) => useChatStream(b), bid, qc);
  return { ...h, qc, spy };
}

describe('useChatStream', () => {
  it('sends the role picked under Acting as with the message, and an empty role when none is picked', async () => {
    const { fn } = stubStreams();
    const posted = () => fn.mock.calls.filter(([u]) => !u.endsWith('/company/rules')).map(([, init]) => JSON.parse(String(init?.body)));
    const none = await start();
    await act(async () => { void none.result.current!.send('mine?'); });
    expect(posted()[0]).toMatchObject({ message: 'mine?', acting_as: '' });
    await none.unmount();
    window.localStorage.setItem('actingAs', 'CFO');
    const picked = await start();
    await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
    await act(async () => { void picked.result.current!.send('mine?'); });
    expect(posted()[1]).toMatchObject({ message: 'mine?', acting_as: 'CFO' });
  });

  it('a turn shows its answer as it arrives and, when it ends, writes it into the history and reloads the chat and the outlines', async () => {
    const { streams } = stubStreams();
    const { result, qc, spy } = await start();
    let turn: Promise<void> = Promise.resolve();
    await act(async () => { turn = result.current!.send('hi'); });
    await act(async () => { streams[0].feed.send({ type: 'text', delta: 'Hello ' }); });
    expect(result.current!.pending?.text).toBe('Hello ');
    await act(async () => {
      streams[0].feed.send({ type: 'done', message: answer });
      streams[0].feed.end();
      await turn;
    });
    expect(result.current!.pending).toBeNull();
    const history = qc.getQueryData<ChatMessage[]>(keys.chat('b'));
    expect(history?.map((m) => m.text)).toEqual(['hi', 'Hello there']);
    expect(invalidated(spy)).toEqual(expect.arrayContaining([keys.chat('b'), keys.outlines('b')]));
  });

  it('moving to another bid stops the turn: the stream is aborted, nothing is written or reloaded, and nothing is shown', async () => {
    const { streams } = stubStreams();
    const { result, qc, spy, rerender } = await start();
    let turn: Promise<void> = Promise.resolve();
    await act(async () => { turn = result.current!.send('hi'); });
    await act(async () => { streams[0].feed.send({ type: 'text', delta: 'Hel' }); });
    expect(result.current!.pending?.text).toBe('Hel');
    spy.mockClear();
    await rerender('other');
    await act(async () => { await turn; });
    expect(streams[0].signal?.aborted).toBe(true);
    expect(result.current!.pending).toBeNull();
    expect(result.current!.error).toBe('');
    expect(qc.getQueryData(keys.chat('b'))).toBeUndefined();
    expect(spy).not.toHaveBeenCalled();
  });

  it('leaving the page stops the turn', async () => {
    const { streams } = stubStreams();
    const { result, qc, spy, unmount } = await start();
    let turn: Promise<void> = Promise.resolve();
    await act(async () => { turn = result.current!.send('hi'); });
    await act(async () => { streams[0].feed.send({ type: 'text', delta: 'Hel' }); });
    spy.mockClear();
    await unmount();
    await act(async () => { await turn; });
    expect(streams[0].signal?.aborted).toBe(true);
    expect(qc.getQueryData(keys.chat('b'))).toBeUndefined();
    expect(spy).not.toHaveBeenCalled();
  });

  it('a changed event reloads only what it names', async () => {
    const { streams } = stubStreams();
    const { result, spy } = await start();
    let turn: Promise<void> = Promise.resolve();
    await act(async () => { turn = result.current!.send('hi'); });
    spy.mockClear();
    await act(async () => { streams[0].feed.send({ type: 'changed', what: ['matrix'] }); });
    const keysSeen = invalidated(spy);
    expect(keysSeen).toEqual(expect.arrayContaining([['bid', 'b', 'matrix'], ['bid', 'b', 'changes']]));
    expect(keysSeen).not.toContainEqual(['bid', 'b', 'facts']);
    await act(async () => { streams[0].feed.end(); await turn; });
  });

  it('a turn the server failed reloads everything at its end', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'boom' }), { status: 500 })));
    const { result, spy } = await start();
    await act(async () => { await result.current!.send('hi'); });
    expect(result.current!.error).toBe('boom');
    const seen = invalidated(spy);
    for (const kind of ['facts', 'conflicts', 'values', 'changes', 'overview', 'matrix', 'cards']) {
      expect(seen).toContainEqual(['bid', 'b', kind]);
    }
  });
});
