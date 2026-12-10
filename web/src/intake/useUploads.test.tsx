// @vitest-environment happy-dom
import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { useUploads } from './useUploads';
import { renderHook } from '../test/render';

afterEach(() => vi.unstubAllGlobals());

const ACCEPTED = ['.pdf', '.md'];
const file = (name: string) => new File(['x'], name);
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const document = { no: 1, file_name: 'a.pdf' };

/** A fetch that answers each upload with `reply(name)` and any other call (the reloads an upload triggers) with an empty list. */
function stubFetch(reply: (name: string) => Promise<Response> | Response) {
  const fn = vi.fn(async (url: string) => {
    const name = new URL(url, 'http://x').searchParams.get('name');
    return name === null ? json([]) : reply(name);
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}
const sent = (fn: ReturnType<typeof stubFetch>): string[] =>
  fn.mock.calls.map(([u]) => new URL(u, 'http://x').searchParams.get('name')).filter((n): n is string => n !== null);

const start = (accepted: readonly string[] = ACCEPTED) => renderHook((a: readonly string[]) => useUploads('b', a), accepted);

describe('useUploads', () => {
  it('a file of a type the server does not read is named and never sent; each other file is sent once', async () => {
    const fn = stubFetch(() => json(document));
    const { result } = await start();
    await act(async () => { result.current!.add([file('a.pdf'), file('x.vtt'), file('c.md')]); });
    expect(result.current!.refused).toEqual(['x.vtt']);
    expect(sent(fn)).toEqual(['a.pdf', 'c.md']);
  });

  it('until the accepted types have loaded every file is sent', async () => {
    const fn = stubFetch(() => json(document));
    const { result } = await start([]);
    await act(async () => { result.current!.add([file('x.vtt')]); });
    expect(result.current!.refused).toEqual([]);
    expect(sent(fn)).toEqual(['x.vtt']);
  });

  it("a failed upload shows a failed row with the server's words; Try again sends the same file again; success removes the row", async () => {
    let calls = 0;
    const fn = stubFetch(() => (++calls === 1 ? json({ detail: 'this file type is not supported' }, 400) : json(document)));
    const { result } = await start();
    await act(async () => { result.current!.add([file('a.pdf')]); });
    expect(result.current!.items).toEqual([expect.objectContaining({ name: 'a.pdf', state: 'failed', error: 'this file type is not supported' })]);
    await act(async () => { result.current!.retry(result.current!.items[0].key); });
    expect(sent(fn)).toEqual(['a.pdf', 'a.pdf']);
    expect(result.current!.items).toEqual([]);
  });

  it('Remove drops a failed row without sending', async () => {
    const fn = stubFetch(() => json({ detail: 'nope' }, 400));
    const { result } = await start();
    await act(async () => { result.current!.add([file('a.pdf')]); });
    expect(result.current!.items).toHaveLength(1);
    await act(async () => { result.current!.dismiss(result.current!.items[0].key); });
    expect(result.current!.items).toEqual([]);
    expect(sent(fn)).toEqual(['a.pdf']);
  });

  it('the same file added again while it is still uploading is not sent again', async () => {
    let release: (r: Response) => void = () => undefined;
    const fn = stubFetch(() => new Promise<Response>((resolve) => { release = resolve; }));
    const { result } = await start();
    await act(async () => { result.current!.add([file('a.pdf')]); });
    await act(async () => { result.current!.add([file('a.pdf')]); });
    expect(sent(fn)).toEqual(['a.pdf']);
    expect(result.current!.items).toHaveLength(1);
    await act(async () => { release(json(document)); });
    expect(result.current!.items).toEqual([]);
  });
});
