// @vitest-environment happy-dom
import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { keys, useCategoryNames } from './queries';
import { renderHook, testClient } from '../test/render';

afterEach(() => vi.unstubAllGlobals());

describe('useCategoryNames', () => {
  it('category names come from the server, by code; empty until loaded', async () => {
    let release: (r: Response) => void = () => undefined;
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>((resolve) => { release = resolve; })));
    const qc = testClient();
    const { result } = await renderHook(() => useCategoryNames(), null, qc);
    expect(result.current).toEqual({});
    const labels = { accepted: ['.pdf'], categories: [{ code: 'cat_a', name: 'First' }, { code: 'cat_b', name: 'Second' }] };
    await act(async () => {
      release(new Response(JSON.stringify(labels), { status: 200 }));
      await qc.getQueryCache().find({ queryKey: keys.labels })?.promise;
    });
    expect(result.current).toEqual({ cat_a: 'First', cat_b: 'Second' });
  });
});
