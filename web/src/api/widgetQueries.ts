// The Overview's widgets (docs/overview-widgets-proposal.md): the bid's widgets, the library, and every change to them.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { changed } from './changed';
import { getJson, writeJson } from './http';
import { keys } from './queries';
import type { LibraryWidget, Widget, WidgetFields, WidgetPreview, WidgetProposal, WidgetRefined, WidgetScope, WidgetTried } from './types';

const POLL_MS = 2000;

/** The bid's widgets, asked again every few seconds while one is being written. */
export const useWidgets = (bid: string) =>
  useQuery({
    queryKey: keys.widgets(bid),
    queryFn: async () => (await getJson<{ widgets: Widget[] }>(`/bids/${bid}/widgets`)).widgets,
    refetchInterval: (q) => (q.state.data?.some((w) => w.writing) ? POLL_MS : false),
  });

export const useLibrary = (bid: string, enabled = true) =>
  useQuery({
    queryKey: keys.library(bid), enabled,
    queryFn: async () => (await getJson<{ widgets: LibraryWidget[] }>(`/bids/${bid}/widgets/library`)).widgets,
  });

/** A widget write: the widgets and the layout (a new widget is a new card) are read again. */
function useWidgetWrite<In, Out>(bid: string, fn: (input: In) => Promise<Out>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => Promise.all([changed(qc, bid, ['widgets']), qc.invalidateQueries({ queryKey: keys.overviewLayout(bid) })]),
  });
}

export const usePropose = (bid: string) =>
  useMutation({ mutationFn: (description: string) => writeJson<WidgetProposal>('POST', `/bids/${bid}/widgets/propose`, { description }) });

/** How a written widget is drawn: a write-up, or a table with its columns. */
type Form = { shape: 'writeup' | 'table'; columns: string[] };

export const useRefine = (bid: string) =>
  useMutation({ mutationFn: (b: { about: string; scope: WidgetScope; said: string } & Form) => writeJson<WidgetRefined>('POST', `/bids/${bid}/widgets/refine`, b) });

/** The facts a scope selects on this bid, for a widget that is not being changed. */
export const usePreview = (bid: string, scope: WidgetScope, enabled: boolean) =>
  useQuery({
    queryKey: [...keys.widgets(bid), 'preview', JSON.stringify(scope)], enabled,
    queryFn: () => writeJson<WidgetPreview>('POST', `/bids/${bid}/widgets/preview`, { scope }),
  });

export const useCreateWidget = (bid: string) =>
  useWidgetWrite(bid, (b: WidgetFields & { library: boolean }) => writeJson<Widget>('POST', `/bids/${bid}/widgets`, b));

export const useEditWidget = (bid: string) =>
  useWidgetWrite(bid, ({ id, fields }: { id: string; fields: WidgetFields }) => writeJson<Widget>('PUT', `/bids/${bid}/widgets/${id}`, fields));

export const useWriteWidget = (bid: string) =>
  useWidgetWrite(bid, (id: string) => writeJson<Widget>('POST', `/bids/${bid}/widgets/${id}/write`));

/** Pin a write-up or a chart the chat stored to the Overview. */
export const usePin = (bid: string) =>
  useWidgetWrite(bid, (b: { writeup_id?: string; chart_id?: string; table_id?: string }) => writeJson<Widget>('POST', `/bids/${bid}/widgets/pin`, b));

export const useToLibrary = (bid: string) =>
  useWidgetWrite(bid, (id: string) => writeJson<Widget>('POST', `/bids/${bid}/widgets/${id}/library`));

export const useAddFromLibrary = (bid: string) =>
  useWidgetWrite(bid, (id: string) => writeJson<Widget>('POST', `/bids/${bid}/widgets/library/${id}`));

export const useRemoveWidget = (bid: string) =>
  useWidgetWrite(bid, (id: string) => writeJson<{ ok: boolean }>('DELETE', `/bids/${bid}/widgets/${id}`));

export const useDeleteFromLibrary = (bid: string) =>
  useWidgetWrite(bid, (id: string) => writeJson<{ ok: boolean }>('DELETE', `/widgets/library/${id}`));

/** Write a draft once to see it, before it is added or saved: only the write-up or table is stored. */
export const useTryWidget = (bid: string) =>
  useMutation({ mutationFn: (b: { about: string; scope: WidgetScope } & Form) => writeJson<WidgetTried>('POST', `/bids/${bid}/widgets/try`, b) });
