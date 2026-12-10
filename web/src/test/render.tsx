// Test-only: renders a component or a hook in a DOM (happy-dom). Nothing in the app imports this folder, so it is not bundled.
import { act, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { notifyManager, QueryClient, QueryClientProvider } from '@tanstack/react-query';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
// The query cache tells components of a change on a timer by default; here it does so at once, so a test never waits on a timer.
notifyManager.setScheduler((run) => run());

export const testClient = () => new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });

/** Renders a node in a fresh container with its own query client; `update` renders another node in the same root, `unmount` takes it down. */
export async function render(node: ReactNode, qc = testClient()) {
  const host = document.body.appendChild(document.createElement('div'));
  const root = createRoot(host);
  const show = (n: ReactNode) => act(async () => root.render(<QueryClientProvider client={qc}>{n}</QueryClientProvider>));
  await show(node);
  return { host, qc, update: show, unmount: () => act(async () => root.unmount()) };
}

/** Runs a hook in a component; `result.current` is its latest return value, `rerender` passes new props. */
export async function renderHook<P, R>(hook: (props: P) => R, props: P, qc = testClient()) {
  const result: { current: R | null } = { current: null };
  function Probe({ p }: { p: P }) {
    result.current = hook(p);
    return null;
  }
  const r = await render(<Probe p={props} />, qc);
  return { ...r, result, rerender: (p: P) => r.update(<Probe p={p} />) };
}
